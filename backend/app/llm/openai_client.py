"""OpenAI implementations of the LLM ports.

The chat service speaks one conversation format (see `app.llm.base`). This adapter
translates that format to Chat Completions on the way in and normalises stop
reasons on the way out, so nothing above this file knows which vendor is in use.
"""

import json
from collections.abc import AsyncIterator
from typing import Any

import openai

from app.domain import MeetingInsights
from app.ingest.extractor import EXTRACTION_SYSTEM_PROMPT, InsightsPayload, build_extraction_message, to_insights
from app.llm.base import LLMError, ToolCall, TurnResult
from app.logging import get_logger

log = get_logger(__name__)

_MAX_OUTPUT_TOKENS = 16000

# Chat Completions finish reasons mapped to the vocabulary the chat service checks.
_STOP_REASONS = {"stop": "end_turn", "tool_calls": "tool_use", "length": "max_tokens", "content_filter": "refusal"}


def _translate(error: openai.APIError) -> LLMError:
    """Map SDK errors to something we can show a user. Most specific first."""
    if isinstance(error, openai.AuthenticationError | openai.PermissionDeniedError):
        return LLMError("The OpenAI API key was rejected. Check OPENAI_API_KEY.")
    if isinstance(error, openai.RateLimitError):
        return LLMError("The model is rate limited or out of quota right now. Try again in a moment.", retryable=True)
    if isinstance(error, openai.APIConnectionError):
        return LLMError("Could not reach the model provider. Check the network and try again.", retryable=True)
    if isinstance(error, openai.APIStatusError) and error.status_code >= 500:
        return LLMError("The model provider had an error. Try again.", retryable=True)
    return LLMError("The model request failed. See the server logs for details.")


def to_openai_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "strict": tool.get("strict", False),
                "parameters": tool["input_schema"],
            },
        }
        for tool in tools
    ]


def to_openai_messages(system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Translate the port's conversation format to Chat Completions messages."""
    out: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for message in messages:
        content = message["content"]
        if isinstance(content, str):
            out.append({"role": message["role"], "content": content})
        elif message["role"] == "assistant":
            # `content` is what this adapter returned in TurnResult.content: a ready assistant message.
            out.append(content)
        else:
            # One user message carrying tool results becomes one `tool` message per result.
            for result in content:
                text = result["content"]
                if result.get("is_error"):
                    text = f"ERROR: {text}"
                out.append({"role": "tool", "tool_call_id": result["tool_use_id"], "content": text})
    return out


class OpenAIChatModel:
    def __init__(self, client: openai.AsyncOpenAI, model: str) -> None:
        self._client = client
        self.model = model

    async def stream_turn(
        self, *, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], allow_tools: bool = True
    ) -> AsyncIterator[str | TurnResult]:
        text_parts: list[str] = []
        calls: dict[int, dict[str, str]] = {}
        finish_reason: str | None = None
        refused = False
        input_tokens = output_tokens = 0

        try:
            stream = await self._client.chat.completions.create(
                model=self.model,
                messages=to_openai_messages(system, messages),
                tools=to_openai_tools(tools),
                tool_choice="auto" if allow_tools else "none",
                # Chat Completions rejects function tools combined with reasoning on these models
                # (that needs the Responses API), so chat runs without reasoning. CHAT_EFFORT is
                # therefore Anthropic-only; extraction below has no tools and does use its effort.
                reasoning_effort="none",
                max_completion_tokens=_MAX_OUTPUT_TOKENS,
                stream=True,
                stream_options={"include_usage": True},
            )
            async for chunk in stream:
                if chunk.usage is not None:
                    input_tokens = chunk.usage.prompt_tokens
                    output_tokens = chunk.usage.completion_tokens
                if not chunk.choices:
                    continue
                choice = chunk.choices[0]
                finish_reason = choice.finish_reason or finish_reason
                delta = choice.delta
                if getattr(delta, "refusal", None):
                    refused = True
                if delta.content:
                    text_parts.append(delta.content)
                    yield delta.content
                # Tool calls arrive in fragments keyed by index: id and name first, arguments in pieces.
                for fragment in delta.tool_calls or []:
                    call = calls.setdefault(fragment.index, {"id": "", "name": "", "arguments": ""})
                    if fragment.id:
                        call["id"] = fragment.id
                    if fragment.function and fragment.function.name:
                        call["name"] = fragment.function.name
                    if fragment.function and fragment.function.arguments:
                        call["arguments"] += fragment.function.arguments
        except openai.APIError as error:
            log.error("llm.chat_failed", error=str(error), error_type=type(error).__name__)
            raise _translate(error) from error

        text = "".join(text_parts)
        ordered = [calls[index] for index in sorted(calls)]
        assistant_message: dict[str, Any] = {"role": "assistant", "content": text or None}
        if ordered:
            assistant_message["tool_calls"] = [
                {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}}
                for c in ordered
            ]

        yield TurnResult(
            content=assistant_message,
            text=text,
            tool_calls=[ToolCall(id=c["id"], name=c["name"], input=_parse_arguments(c["arguments"])) for c in ordered],
            stop_reason="refusal" if refused else _STOP_REASONS.get(finish_reason or "", finish_reason),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )


def _parse_arguments(raw: str) -> dict[str, Any]:
    """Malformed arguments become an empty input; the tool layer then reports a validation error to the model."""
    try:
        parsed = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


class OpenAIInsightExtractor:
    def __init__(self, client: openai.AsyncOpenAI, model: str, effort: str) -> None:
        self._client = client
        self._model = model
        self._effort = effort

    async def extract(self, title: str, transcript: str, duration_seconds: int) -> MeetingInsights:
        try:
            response = await self._client.chat.completions.parse(
                model=self._model,
                messages=[
                    {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                    {"role": "user", "content": build_extraction_message(title, transcript)},
                ],
                reasoning_effort=self._effort,
                max_completion_tokens=_MAX_OUTPUT_TOKENS,
                response_format=InsightsPayload,
            )
        except openai.LengthFinishReasonError as error:
            raise LLMError("Insight extraction did not complete (stop reason: max_tokens).") from error
        except openai.ContentFilterFinishReasonError as error:
            raise LLMError("Insight extraction did not complete (stop reason: refusal).") from error
        except openai.APIError as error:
            log.error("llm.extraction_failed", error=str(error), error_type=type(error).__name__)
            raise _translate(error) from error

        message = response.choices[0].message
        if message.parsed is None:
            reason = "refusal" if message.refusal else response.choices[0].finish_reason
            raise LLMError(f"Insight extraction did not complete (stop reason: {reason}).")
        if response.usage is not None:
            log.info(
                "llm.extraction_done",
                model=self._model,
                input_tokens=response.usage.prompt_tokens,
                output_tokens=response.usage.completion_tokens,
            )
        return to_insights(message.parsed, duration_seconds)
