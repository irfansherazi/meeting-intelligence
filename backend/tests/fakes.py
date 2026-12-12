"""Test doubles for the ports. Deterministic, no network, no model."""

import hashlib
import math
import re
from collections.abc import AsyncIterator
from typing import Any

from app.domain import MeetingInsights, RetrievedChunk
from app.llm.base import LLMError, ToolCall, TurnResult


class HashEmbedder:
    """Bag-of-words hashed into a fixed vector. Texts sharing words land close together."""

    dimensions = 384

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            bucket = int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dimensions
            vector[bucket] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class ScriptedChatModel:
    """Plays back a fixed list of turns and records what it was sent."""

    model = "scripted-model"

    def __init__(self, turns: list[TurnResult | LLMError]) -> None:
        self._turns = list(turns)
        self.requests: list[dict[str, Any]] = []

    async def stream_turn(
        self, *, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], allow_tools: bool = True
    ) -> AsyncIterator[str | TurnResult]:
        self.requests.append({"system": system, "messages": list(messages), "allow_tools": allow_tools})
        turn = self._turns.pop(0)
        if isinstance(turn, LLMError):
            raise turn
        for word in turn.text.split(" "):
            if word:
                yield word + " "
        yield turn


def text_turn(text: str) -> TurnResult:
    return TurnResult(
        content=[{"type": "text", "text": text}], text=text, stop_reason="end_turn", input_tokens=10, output_tokens=5
    )


def tool_turn(*calls: tuple[str, dict[str, Any]], text: str = "") -> TurnResult:
    tool_calls = [ToolCall(id=f"call_{i}", name=name, input=args) for i, (name, args) in enumerate(calls)]
    return TurnResult(
        content=[{"type": "tool_use"}],
        text=text,
        tool_calls=tool_calls,
        stop_reason="tool_use",
        input_tokens=10,
        output_tokens=5,
    )


class StaticExtractor:
    def __init__(self, insights: MeetingInsights | None = None, error: Exception | None = None) -> None:
        self._insights = insights
        self._error = error

    async def extract(self, title: str, transcript: str, duration_seconds: int) -> MeetingInsights:
        if self._error:
            raise self._error
        assert self._insights is not None
        return self._insights


def make_chunk(chunk_id: int, text: str = "[00:10] Ana: hello", meeting_id: str = "m1") -> RetrievedChunk:
    return RetrievedChunk(
        id=chunk_id,
        meeting_id=meeting_id,
        meeting_title="Weekly sync",
        meeting_date=None,
        start_seconds=10,
        end_seconds=40,
        speakers=["Ana"],
        text=text,
    )


class InMemoryLibrary:
    """Stands in for the database behind ChatTools, HybridRetriever and ChatService."""

    def __init__(
        self, chunks: list[RetrievedChunk] | None = None, insights: list[dict[str, Any]] | None = None
    ) -> None:
        self.chunks = {c.id: c for c in (chunks or [])}
        self.insights = insights or []
        self.traces: list[dict[str, Any]] = []
        self.search_calls: list[dict[str, Any]] = []

    async def vector_search(
        self, embedding: list[float], limit: int, meeting_id: str | None = None, speaker: str | None = None
    ) -> list[int]:
        self.search_calls.append({"kind": "vector", "meeting_id": meeting_id, "speaker": speaker})
        return list(self.chunks)[:limit]

    async def keyword_search(
        self, query: str, limit: int, meeting_id: str | None = None, speaker: str | None = None
    ) -> list[int]:
        self.search_calls.append({"kind": "keyword", "meeting_id": meeting_id, "speaker": speaker})
        return list(reversed(self.chunks))[:limit]

    async def get_chunks(self, ids: list[int]) -> dict[int, RetrievedChunk]:
        return {i: self.chunks[i] for i in ids if i in self.chunks}

    async def list_meetings(self) -> list[dict[str, Any]]:
        return []

    async def list_insights(
        self, kind: str | None = None, meeting_id: str | None = None, owner: str | None = None
    ) -> list[dict[str, Any]]:
        self.search_calls.append({"kind": f"insights:{kind}", "meeting_id": meeting_id, "owner": owner})
        return [i for i in self.insights if kind is None or i["kind"] == kind]

    async def save_trace(self, trace: dict[str, Any]) -> str:
        self.traces.append(trace)
        return "trace-1"
