"""HTTP routes. Thin: validate, delegate to a service, shape the response."""

import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse

from app.api.schemas import ChatRequest, FeedbackRequest, SearchRequest
from app.chat.service import citation_payload
from app.container import Container
from app.db import is_uuid
from app.ingest.parser import TranscriptParseError
from app.logging import get_logger

log = get_logger(__name__)
router = APIRouter()


def _container(request: Request) -> Container:
    return request.app.state.container


def _require_uuid(value: str, what: str = "meeting") -> str:
    if not is_uuid(value):
        raise HTTPException(404, f"Unknown {what}.")
    return value


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    await _container(request).db.ping()
    return {"status": "ok"}


@router.get("/api/config")
async def config(request: Request) -> dict[str, Any]:
    container = _container(request)
    return {
        "llm_configured": container.chat is not None,
        "llm_provider": container.settings.provider,
        "chat_model": container.settings.resolved_chat_model,
        "embedding_model": container.settings.embedding_model,
    }


@router.get("/api/meetings")
async def list_meetings(request: Request) -> list[dict[str, Any]]:
    return await _container(request).db.list_meetings()


@router.post("/api/meetings", status_code=201)
async def upload_meeting(request: Request, file: UploadFile, background: BackgroundTasks) -> dict[str, Any]:
    container = _container(request)
    limit = container.settings.max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Transcript is larger than {limit // 1000} KB.")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise HTTPException(422, "Transcript must be a UTF-8 text file.") from error

    fallback_title = (file.filename or "Untitled meeting").rsplit(".", 1)[0]
    try:
        meeting_id, transcript = await container.ingest.ingest(text, fallback_title)
    except TranscriptParseError as error:
        raise HTTPException(422, str(error)) from error

    background.add_task(container.ingest.extract_insights, meeting_id, transcript.title or fallback_title, transcript)
    return {"id": meeting_id, "utterances": len(transcript.utterances)}


@router.post("/api/meetings/samples", status_code=201)
async def load_samples(request: Request, background: BackgroundTasks) -> dict[str, Any]:
    container = _container(request)
    loaded = []
    for name, text in await container.ingest.sample_transcripts():
        meeting_id, transcript = await container.ingest.ingest(text, name)
        background.add_task(container.ingest.extract_insights, meeting_id, transcript.title or name, transcript)
        loaded.append(meeting_id)
    return {"loaded": loaded}


@router.get("/api/meetings/{meeting_id}")
async def get_meeting(request: Request, meeting_id: str) -> dict[str, Any]:
    meeting = await _container(request).db.get_meeting(_require_uuid(meeting_id))
    if meeting is None:
        raise HTTPException(404, "Unknown meeting.")
    return meeting


@router.delete("/api/meetings/{meeting_id}", status_code=204)
async def delete_meeting(request: Request, meeting_id: str) -> None:
    if not await _container(request).db.delete_meeting(_require_uuid(meeting_id)):
        raise HTTPException(404, "Unknown meeting.")


@router.post("/api/search")
async def search(request: Request, body: SearchRequest) -> dict[str, Any]:
    """Retrieval without the model. Used by the eval harness and for debugging."""
    if body.meeting_id:
        _require_uuid(body.meeting_id)
    chunks = await _container(request).retriever.search(
        body.query, body.top_k, body.meeting_id, body.speaker, body.mode
    )
    return {"results": [{**citation_payload(chunk), "score": chunk.score} for chunk in chunks]}


@router.post("/api/chat")
async def chat(request: Request, body: ChatRequest) -> StreamingResponse:
    container = _container(request)
    if container.chat is None:
        raise HTTPException(
            503, "Chat is unavailable: set ANTHROPIC_API_KEY or OPENAI_API_KEY and restart the backend."
        )
    if len(body.question) > container.settings.max_question_chars:
        raise HTTPException(422, f"Question is longer than {container.settings.max_question_chars} characters.")

    scope_title = None
    if body.meeting_id:
        meeting = await container.db.get_meeting(_require_uuid(body.meeting_id))
        if meeting is None:
            raise HTTPException(404, "Unknown meeting.")
        scope_title = meeting["title"]

    chat_service = container.chat

    async def events() -> AsyncIterator[str]:
        try:
            async for event in chat_service.answer(
                body.question, [m.model_dump() for m in body.history], body.meeting_id, scope_title
            ):
                yield f"data: {json.dumps(event)}\n\n"
        except Exception:
            log.exception("chat.stream_crashed")
            yield f"data: {json.dumps({'type': 'error', 'message': 'Something went wrong while answering.'})}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/api/feedback", status_code=204)
async def feedback(request: Request, body: FeedbackRequest) -> None:
    if not await _container(request).db.rate_trace(_require_uuid(body.trace_id, "trace"), body.rating):
        raise HTTPException(404, "Unknown trace.")
