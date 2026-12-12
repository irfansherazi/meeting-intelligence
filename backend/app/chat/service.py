"""The chat turn: a bounded tool loop that streams events to the caller."""

import time
from collections.abc import AsyncIterator
from typing import Any, Protocol

from app.chat.citations import validate_citations
from app.chat.prompts import build_system_prompt
from app.chat.tools import TOOL_DEFINITIONS, ChatTools
from app.domain import RetrievedChunk, format_timestamp
from app.llm.base import ChatModel, LLMError, TurnResult
from app.logging import get_logger

log = get_logger(__name__)

Event = dict[str, Any]


class TraceStore(Protocol):
    async def get_chunks(self, ids: list[int]) -> dict[int, RetrievedChunk]: ...

    async def save_trace(self, trace: dict[str, Any]) -> str: ...


class ChatService:
    def __init__(
        self,
        model: ChatModel,
        tools: ChatTools,
        store: TraceStore,
        max_tool_iterations: int = 5,
        max_history_messages: int = 8,
    ) -> None:
        self._model = model
        self._tools = tools
        self._store = store
        self._max_iterations = max_tool_iterations
        self._max_history = max_history_messages

    async def answer(
        self,
        question: str,
        history: list[dict[str, str]],
        scope_meeting_id: str | None = None,
        scope_title: str | None = None,
    ) -> AsyncIterator[Event]:
        """Yield status, token, reset, citations, done and error events for one question."""
        started = time.monotonic()
        system = build_system_prompt(scope_title)
        # Earlier turns are carried as plain text only: tool results from old turns are
        # dropped, which keeps the context small and flat as a conversation grows.
        messages: list[dict[str, Any]] = [
            {"role": m["role"], "content": m["content"]} for m in history[-self._max_history :]
        ]
        messages.append({"role": "user", "content": question})

        retrieved: set[int] = set()
        tool_log: list[dict[str, Any]] = []
        input_tokens = output_tokens = 0
        final: TurnResult | None = None

        try:
            for iteration in range(self._max_iterations):
                # On the last allowed iteration the model must answer with what it has.
                allow_tools = iteration < self._max_iterations - 1
                turn: TurnResult | None = None
                async for item in self._model.stream_turn(
                    system=system, messages=messages, tools=TOOL_DEFINITIONS, allow_tools=allow_tools
                ):
                    if isinstance(item, TurnResult):
                        turn = item
                    else:
                        yield {"type": "token", "text": item}
                if turn is None:
                    raise LLMError("The model returned no response.")
                input_tokens += turn.input_tokens
                output_tokens += turn.output_tokens
                final = turn

                if turn.stop_reason == "refusal":
                    yield {"type": "error", "message": "The model declined to answer this question."}
                    return
                if turn.stop_reason == "max_tokens":
                    yield {"type": "error", "message": "The answer was cut off because it grew too long."}
                    return
                if not turn.tool_calls:
                    break

                # Anything the model said before calling tools was a preamble, not the answer.
                yield {"type": "reset"}
                messages.append({"role": "assistant", "content": turn.content})
                results = []
                for call in turn.tool_calls:
                    outcome = await self._tools.execute(call.name, call.input, scope_meeting_id)
                    retrieved.update(outcome.chunk_ids)
                    tool_log.append(
                        {
                            "name": call.name,
                            "input": call.input,
                            "results": len(outcome.chunk_ids),
                            "error": outcome.is_error,
                        }
                    )
                    yield {"type": "status", "message": outcome.label}
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": call.id,
                            "content": outcome.content,
                            "is_error": outcome.is_error,
                        }
                    )
                # All results for one assistant turn go back in a single user message.
                messages.append({"role": "user", "content": results})
        except LLMError as error:
            yield {"type": "error", "message": error.user_message}
            return

        answer = final.text if final else ""
        valid_ids, invalid = validate_citations(answer, retrieved)
        chunks = await self._store.get_chunks(valid_ids)
        latency_ms = int((time.monotonic() - started) * 1000)

        trace_id = await self._store.save_trace(
            {
                "question": question,
                "answer": answer,
                "scope_meeting": scope_meeting_id,
                "model": self._model.model,
                "tool_calls": tool_log,
                "retrieved_ids": sorted(retrieved),
                "cited_ids": valid_ids,
                "invalid_citations": invalid,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "latency_ms": latency_ms,
                "stop_reason": final.stop_reason if final else None,
            }
        )
        log.info(
            "chat.turn",
            trace_id=trace_id,
            model=self._model.model,
            tool_calls=len(tool_log),
            retrieved=len(retrieved),
            cited=len(valid_ids),
            invalid_citations=invalid,
            grounded=bool(valid_ids) or not retrieved,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
        )

        yield {
            "type": "citations",
            "citations": [citation_payload(chunks[i]) for i in valid_ids if i in chunks],
            "invalid": invalid,
        }
        yield {
            "type": "done",
            "trace_id": trace_id,
            "model": self._model.model,
            "tool_calls": tool_log,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "latency_ms": latency_ms,
        }


def citation_payload(chunk: RetrievedChunk) -> dict[str, Any]:
    return {
        "id": chunk.cite_id,
        "meeting_id": chunk.meeting_id,
        "meeting_title": chunk.meeting_title,
        "meeting_date": chunk.meeting_date.isoformat() if chunk.meeting_date else None,
        "start_seconds": chunk.start_seconds,
        "end_seconds": chunk.end_seconds,
        "time": format_timestamp(chunk.start_seconds),
        "speakers": chunk.speakers,
        "text": chunk.text,
    }
