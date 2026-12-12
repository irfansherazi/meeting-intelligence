"""Claude implementations of the LLM ports."""

from collections.abc import AsyncIterator
from typing import Any

import anthropic

from app.domain import MeetingInsights
from app.ingest.extractor import EXTRACTION_SYSTEM_PROMPT, InsightsPayload, build_extraction_message, to_insights
from app.llm.base import LLMError, ToolCall, TurnResult
from app.logging import get_logger

log = get_logger(__name__)

_FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _translate(error: anthropic.APIError) -> LLMError:
    """Map SDK errors to something we can show a user. Most specific first."""
    if isinstance(error, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
        return LLMError("The Anthropic API key was rejected. Check ANTHROPIC_API_KEY.")
    if isinstance(error, anthropic.RateLimitError):
        return LLMError("The model is rate limited right now. Try again in a moment.", retryable=True)
    if isinstance(error, anthropic.APIConnectionError):
        return LLMError("Could not reach the model provider. Check the network and try again.", retryable=True)
    if isinstance(error, anthropic.APIStatusError) and error.status_code >= 500:
        return LLMError("The model provider had an error. Try again.", retryable=True)
    return LLMError("The model request failed. See the server logs for details.")


class AnthropicChatModel:
    def __init__(self, client: anthropic.AsyncAnthropic, model: str, effort: str, refusal_fallback: bool) -> None:
        self._client = client
        self.model = model
        self._effort = effort
        self._refusal_fallback = refusal_fallback

    async def stream_turn(
        self, *, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], allow_tools: bool = True
    ) -> AsyncIterator[str | TurnResult]:
        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": 16000,
            "system": system,
            "messages": messages,
            "tools": tools,
            "output_config": {"effort": self._effort},
        }
        if not allow_tools:
            request["tool_choice"] = {"type": "none"}

        if self._refusal_fallback:
            # If a safety classifier declines, the API re-runs the request on a fallback model
            # inside the same call instead of returning an empty answer.
            stream_manager = self._client.beta.messages.stream(betas=[_FALLBACK_BETA], fallbacks="default", **request)
        else:
            stream_manager = self._client.messages.stream(**request)

        try:
            async with stream_manager as stream:
                async for text in stream.text_stream:
                    yield text
                message = await stream.get_final_message()
        except anthropic.APIError as error:
            log.error("llm.chat_failed", error=str(error), error_type=type(error).__name__)
            raise _translate(error) from error

        yield TurnResult(
            content=message.content,
            text="".join(block.text for block in message.content if block.type == "text"),
            tool_calls=[
                ToolCall(id=block.id, name=block.name, input=dict(block.input))
                for block in message.content
                if block.type == "tool_use" and isinstance(block.input, dict)
            ],
            stop_reason=message.stop_reason,
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
        )


class AnthropicInsightExtractor:
    def __init__(self, client: anthropic.AsyncAnthropic, model: str, effort: str) -> None:
        self._client = client
        self._model = model
        self._effort = effort

    async def extract(self, title: str, transcript: str, duration_seconds: int) -> MeetingInsights:
        try:
            response = await self._client.messages.parse(
                model=self._model,
                max_tokens=16000,
                system=EXTRACTION_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": build_extraction_message(title, transcript)}],
                output_config={"effort": self._effort},
                output_format=InsightsPayload,
            )
        except anthropic.APIError as error:
            log.error("llm.extraction_failed", error=str(error), error_type=type(error).__name__)
            raise _translate(error) from error

        if response.stop_reason in ("refusal", "max_tokens") or response.parsed_output is None:
            raise LLMError(f"Insight extraction did not complete (stop reason: {response.stop_reason}).")
        log.info(
            "llm.extraction_done",
            model=self._model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
        return to_insights(response.parsed_output, duration_seconds)
