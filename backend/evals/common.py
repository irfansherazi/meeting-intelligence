"""Shared helpers for the eval scripts. They talk to a running backend over HTTP."""

import json
from pathlib import Path
from typing import Any

import httpx

from app.domain import parse_timestamp

GOLDEN = Path(__file__).with_name("golden.jsonl")
RESULTS = Path(__file__).with_name("results")


def load_golden() -> list[dict[str, Any]]:
    return [json.loads(line) for line in GOLDEN.read_text().splitlines() if line.strip()]


def meeting_ids(client: httpx.Client) -> dict[str, str]:
    return {m["title"]: m["id"] for m in client.get("/api/meetings").raise_for_status().json()}


def covers(chunk: dict[str, Any], meeting_id: str, timestamps: list[str]) -> bool:
    """True when the chunk is from the expected meeting and spans one of the expected moments."""
    if chunk["meeting_id"] != meeting_id:
        return False
    return any(chunk["start_seconds"] <= parse_timestamp(t) <= chunk["end_seconds"] for t in timestamps)
