"""Tools the chat model can call, and their execution against the meeting library."""

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError

from app.db import is_uuid
from app.domain import RetrievedChunk, format_timestamp
from app.retrieval.search import HybridRetriever

_NULLABLE_STRING = {"type": ["string", "null"]}


def _tool(name: str, description: str, properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    _tool(
        "search_transcripts",
        "Search meeting transcripts for passages relevant to a query. Returns the best-matching "
        "passages with speaker names and timestamps. Matching is both semantic and keyword-based.",
        {
            "query": {"type": "string", "description": "What to look for, in natural language."},
            "meeting_id": {**_NULLABLE_STRING, "description": "Limit to one meeting id, or null for all."},
            "speaker": {**_NULLABLE_STRING, "description": "Limit to passages where this person speaks, or null."},
        },
    ),
    _tool(
        "list_action_items",
        "List every action item extracted from the meetings, with owner, due date and source id.",
        {
            "meeting_id": {**_NULLABLE_STRING, "description": "Limit to one meeting id, or null for all."},
            "owner": {**_NULLABLE_STRING, "description": "Limit to items owned by this person, or null."},
        },
    ),
    _tool(
        "list_decisions",
        "List every decision extracted from the meetings, with its source id.",
        {"meeting_id": {**_NULLABLE_STRING, "description": "Limit to one meeting id, or null for all."}},
    ),
    _tool(
        "list_meetings",
        "List the meetings in the library with id, date, participants and summary.",
        {},
    ),
]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchInput(_Input):
    query: str
    meeting_id: str | None = None
    speaker: str | None = None


class ActionItemsInput(_Input):
    meeting_id: str | None = None
    owner: str | None = None


class DecisionsInput(_Input):
    meeting_id: str | None = None


class LibraryStore(Protocol):
    async def list_meetings(self) -> list[dict[str, Any]]: ...

    async def list_insights(
        self, kind: str | None = None, meeting_id: str | None = None, owner: str | None = None
    ) -> list[dict[str, Any]]: ...


@dataclass(frozen=True)
class ToolOutcome:
    content: str
    label: str
    is_error: bool = False
    chunk_ids: list[int] = field(default_factory=list)


class ChatTools:
    def __init__(self, store: LibraryStore, retriever: HybridRetriever, top_k: int = 6) -> None:
        self._store = store
        self._retriever = retriever
        self._top_k = top_k

    async def execute(self, name: str, raw_input: dict[str, Any], scope_meeting_id: str | None) -> ToolOutcome:
        """Run one tool call. Never raises: failures go back to the model as error results."""
        try:
            if name == "search_transcripts":
                return await self._search(SearchInput.model_validate(raw_input), scope_meeting_id)
            if name == "list_action_items":
                return await self._action_items(ActionItemsInput.model_validate(raw_input), scope_meeting_id)
            if name == "list_decisions":
                return await self._decisions(DecisionsInput.model_validate(raw_input), scope_meeting_id)
            if name == "list_meetings":
                return await self._meetings()
        except ValidationError as error:
            return ToolOutcome(f"Invalid input: {error.errors(include_url=False)}", f"{name} (invalid input)", True)
        return ToolOutcome(f"Unknown tool: {name}", name, True)

    @staticmethod
    def _resolve_meeting(requested: str | None, scope: str | None) -> str | None:
        """The UI scope always wins over what the model asked for."""
        if scope:
            return scope
        if requested and not is_uuid(requested):
            raise _BadMeetingId(requested)
        return requested

    async def _search(self, args: SearchInput, scope: str | None) -> ToolOutcome:
        label = f"Searched transcripts for “{args.query}”"
        try:
            meeting_id = self._resolve_meeting(args.meeting_id, scope)
        except _BadMeetingId as error:
            return ToolOutcome(str(error), label, True)
        chunks = await self._retriever.search(args.query, self._top_k, meeting_id, args.speaker)
        return ToolOutcome(
            json.dumps({"results": [_chunk_payload(chunk) for chunk in chunks]}),
            label,
            chunk_ids=[chunk.id for chunk in chunks],
        )

    async def _action_items(self, args: ActionItemsInput, scope: str | None) -> ToolOutcome:
        label = "Listed action items" + (f" for {args.owner}" if args.owner else "")
        try:
            meeting_id = self._resolve_meeting(args.meeting_id, scope)
        except _BadMeetingId as error:
            return ToolOutcome(str(error), label, True)
        rows = await self._store.list_insights("action_item", meeting_id, args.owner)
        items = [
            {"task": row["text"], "owner": row["owner"], "due": row["due"], **_insight_source(row)} for row in rows
        ]
        return ToolOutcome(json.dumps({"action_items": items}), label, chunk_ids=_chunk_ids(rows))

    async def _decisions(self, args: DecisionsInput, scope: str | None) -> ToolOutcome:
        label = "Listed decisions"
        try:
            meeting_id = self._resolve_meeting(args.meeting_id, scope)
        except _BadMeetingId as error:
            return ToolOutcome(str(error), label, True)
        rows = await self._store.list_insights("decision", meeting_id)
        items = [{"decision": row["text"], **_insight_source(row)} for row in rows]
        return ToolOutcome(json.dumps({"decisions": items}), label, chunk_ids=_chunk_ids(rows))

    async def _meetings(self) -> ToolOutcome:
        rows = await self._store.list_meetings()
        meetings = [
            {
                "id": row["id"],
                "title": row["title"],
                "date": row["meeting_date"].isoformat() if row["meeting_date"] else None,
                "participants": row["participants"],
                "summary": row["summary"],
            }
            for row in rows
        ]
        return ToolOutcome(json.dumps({"meetings": meetings}), "Listed meetings")


class _BadMeetingId(ValueError):
    def __init__(self, value: str) -> None:
        super().__init__(f"'{value}' is not a meeting id. Call list_meetings to get valid ids.")


def _chunk_payload(chunk: RetrievedChunk) -> dict[str, Any]:
    return {
        "id": chunk.cite_id,
        "meeting": chunk.meeting_title,
        "date": chunk.meeting_date.isoformat() if chunk.meeting_date else None,
        "time": f"{format_timestamp(chunk.start_seconds)}-{format_timestamp(chunk.end_seconds)}",
        "text": chunk.text,
    }


def _insight_source(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "meeting": row["meeting_title"],
        "date": row["meeting_date"].isoformat() if row["meeting_date"] else None,
        "time": format_timestamp(row["start_seconds"]),
        "source": f"c{row['chunk_id']}" if row["chunk_id"] else None,
    }


def _chunk_ids(rows: list[dict[str, Any]]) -> list[int]:
    return [row["chunk_id"] for row in rows if row["chunk_id"]]
