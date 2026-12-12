"""The OpenAI adapter against a scripted stream: no network, no key."""

from types import SimpleNamespace as NS
from typing import Any

import pytest

from app.chat.tools import TOOL_DEFINITIONS
from app.config import Settings
from app.llm.base import TurnResult
from app.llm.openai_client import OpenAIChatModel, to_openai_messages, to_openai_tools


def _chunk(content: str | None = None, tool_calls: list[Any] | None = None, finish: str | None = None) -> NS:
    delta = NS(content=content, tool_calls=tool_calls, refusal=None)
    return NS(choices=[NS(delta=delta, finish_reason=finish)], usage=None)


def _call(index: int, call_id: str | None, name: str | None, arguments: str) -> NS:
    return NS(index=index, id=call_id, function=NS(name=name, arguments=arguments))


class _FakeCompletions:
    def __init__(self, chunks: list[NS]) -> None:
        self._chunks = chunks
        self.request: dict[str, Any] = {}

    async def create(self, **request: Any) -> Any:
        self.request = request

        async def stream() -> Any:
            for chunk in self._chunks:
                yield chunk

        return stream()


def _model(chunks: list[NS]) -> tuple[OpenAIChatModel, _FakeCompletions]:
    completions = _FakeCompletions(chunks)
    client = NS(chat=NS(completions=completions))
    return OpenAIChatModel(client, "test-model"), completions  # type: ignore[arg-type]


async def _run(model: OpenAIChatModel, **kwargs: Any) -> tuple[list[str], TurnResult]:
    deltas: list[str] = []
    result: TurnResult | None = None
    async for item in model.stream_turn(system="sys", messages=[{"role": "user", "content": "hi"}], **kwargs):
        if isinstance(item, TurnResult):
            result = item
        else:
            deltas.append(item)
    assert result is not None
    return deltas, result


@pytest.mark.asyncio
async def test_text_turn_streams_deltas_and_reports_usage() -> None:
    usage = NS(choices=[], usage=NS(prompt_tokens=11, completion_tokens=4))
    model, completions = _model([_chunk("Hel"), _chunk("lo"), _chunk(finish="stop"), usage])

    deltas, result = await _run(model, tools=TOOL_DEFINITIONS)

    assert deltas == ["Hel", "lo"]
    assert (result.text, result.tool_calls, result.stop_reason) == ("Hello", [], "end_turn")
    assert (result.input_tokens, result.output_tokens) == (11, 4)
    assert completions.request["tool_choice"] == "auto"
    assert completions.request["messages"][0] == {"role": "system", "content": "sys"}


@pytest.mark.asyncio
async def test_fragmented_tool_calls_are_reassembled_in_order() -> None:
    model, completions = _model(
        [
            _chunk(tool_calls=[_call(0, "call_a", "search_transcripts", '{"query": "pi')]),
            _chunk(tool_calls=[_call(1, "call_b", "list_meetings", "{}")]),
            _chunk(tool_calls=[_call(0, None, None, 'lot", "meeting_id": null, "speaker": null}')]),
            _chunk(finish="tool_calls"),
        ]
    )

    _, result = await _run(model, tools=TOOL_DEFINITIONS, allow_tools=False)

    assert [(c.id, c.name) for c in result.tool_calls] == [
        ("call_a", "search_transcripts"),
        ("call_b", "list_meetings"),
    ]
    assert result.tool_calls[0].input == {"query": "pilot", "meeting_id": None, "speaker": None}
    assert result.stop_reason == "tool_use"
    assert result.content["tool_calls"][0]["function"]["name"] == "search_transcripts"
    assert completions.request["tool_choice"] == "none"


@pytest.mark.asyncio
async def test_length_and_malformed_arguments() -> None:
    model, _ = _model([_chunk(tool_calls=[_call(0, "call_a", "list_meetings", "{not json")]), _chunk(finish="length")])

    _, result = await _run(model, tools=TOOL_DEFINITIONS)

    assert result.stop_reason == "max_tokens"
    assert result.tool_calls[0].input == {}


def test_conversation_translation_round_trips_a_tool_turn() -> None:
    assistant = {"role": "assistant", "content": None, "tool_calls": [{"id": "call_a"}]}
    messages = [
        {"role": "user", "content": "q"},
        {"role": "assistant", "content": assistant},
        {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": "call_a", "content": "found", "is_error": False},
                {"type": "tool_result", "tool_use_id": "call_b", "content": "bad input", "is_error": True},
            ],
        },
    ]

    out = to_openai_messages("sys", messages)

    assert out[1:3] == [{"role": "user", "content": "q"}, assistant]
    assert out[3] == {"role": "tool", "tool_call_id": "call_a", "content": "found"}
    assert out[4] == {"role": "tool", "tool_call_id": "call_b", "content": "ERROR: bad input"}


def test_tool_definitions_become_strict_functions() -> None:
    tools = to_openai_tools(TOOL_DEFINITIONS)

    assert {t["function"]["name"] for t in tools} == {t["name"] for t in TOOL_DEFINITIONS}
    assert all(t["type"] == "function" and t["function"]["strict"] is True for t in tools)
    assert tools[0]["function"]["parameters"]["additionalProperties"] is False


def test_provider_selection() -> None:
    def settings(**kwargs: Any) -> Settings:
        return Settings(_env_file=None, **kwargs)

    assert settings().provider is None
    assert settings(openai_api_key="k").provider == "openai"
    assert settings(openai_api_key="k").resolved_chat_model == "gpt-5.4-mini"
    assert settings(openai_api_key="k", anthropic_api_key="k").provider == "anthropic"
    assert settings(openai_api_key="k", anthropic_api_key="k", llm_provider="openai").provider == "openai"
    assert settings(anthropic_api_key="k", llm_provider="openai").provider is None
    assert settings(openai_api_key="k", chat_model="other").resolved_chat_model == "other"
