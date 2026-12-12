"""LLM ports. The chat and ingest services depend on these, never on a vendor SDK.

Conversation format passed to `ChatModel.stream_turn` (each adapter translates it):
  - plain turns:        {"role": "user" | "assistant", "content": "<text>"}
  - a tool-calling turn: {"role": "assistant", "content": <TurnResult.content, opaque to the caller>}
  - its tool results:    {"role": "user", "content": [{"type": "tool_result", "tool_use_id", "content", "is_error"}]}
Tool definitions are {"name", "description", "strict", "input_schema"}.
Stop reasons the caller relies on: "refusal" and "max_tokens"; anything else means a normal turn.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.domain import MeetingInsights


class LLMError(Exception):
    """A model call failed. `user_message` is safe to show in the UI."""

    def __init__(self, user_message: str, *, retryable: bool = False) -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.retryable = retryable


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class TurnResult:
    """One completed model turn. `content` is appended to the history verbatim."""

    content: Any
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0


class ChatModel(Protocol):
    model: str

    def stream_turn(
        self, *, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], allow_tools: bool = True
    ) -> AsyncIterator[str | TurnResult]:
        """Yield text deltas as they arrive, then exactly one TurnResult."""
        ...


class InsightExtractor(Protocol):
    async def extract(self, title: str, transcript: str, duration_seconds: int) -> MeetingInsights: ...
