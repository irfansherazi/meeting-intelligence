"""Run the real backend with a stand-in model, for UI work without an API key or token spend.

    uv run python -m tests.fake_server            # serves on :8011

The stand-in always searches for the question, then "answers" by quoting the top
passages with citations, plus one invented citation so the UI's handling of a
rejected citation is visible. Everything except the model is the production code.
"""

import asyncio
import json
import os
from collections.abc import AsyncIterator
from typing import Any

import uvicorn

from app.config import Settings
from app.container import Container
from app.db import Database
from app.llm.base import ToolCall, TurnResult
from app.main import create_app
from app.retrieval.embedder import FastEmbedEmbedder


class QuoteTopPassagesModel:
    model = "stand-in (no LLM)"

    async def stream_turn(
        self, *, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], allow_tools: bool = True
    ) -> AsyncIterator[str | TurnResult]:
        last = messages[-1]["content"]
        if isinstance(last, str):
            call = ToolCall("call_0", "search_transcripts", {"query": last, "meeting_id": None, "speaker": None})
            yield "Let me look that up. "
            yield TurnResult(content=[], text="", tool_calls=[call], stop_reason="tool_use", input_tokens=900)
            return

        results = json.loads(last[0]["content"]).get("results", [])
        if not results:
            text = "I could not find that in the transcripts."
        else:
            lines = [f"- {r['text'].splitlines()[0].split('] ', 1)[-1]} [{r['id']}]" for r in results[:3]]
            text = (
                "Here is what the transcripts say:\n\n" + "\n".join(lines) + "\n\nOne **unsupported** claim [c999999]."
            )
        for word in text.split(" "):
            await asyncio.sleep(0.03)
            yield word + " "
        yield TurnResult(content=[], text=text, stop_reason="end_turn", input_tokens=2100, output_tokens=len(text) // 4)


def build() -> Any:
    port = os.environ.get("FRONTEND_PORT", "3011")
    settings = Settings(cors_origins=[f"http://localhost:{port}"])
    embedder = FastEmbedEmbedder(settings.embedding_model, settings.embedding_dimensions)
    container = Container.build(settings, Database(settings.database_url), embedder, QuoteTopPassagesModel(), None)
    return create_app(container)


if __name__ == "__main__":
    uvicorn.run(build(), host="127.0.0.1", port=int(os.environ.get("PORT", "8011")))
