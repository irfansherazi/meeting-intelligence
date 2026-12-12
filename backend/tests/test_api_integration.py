"""End-to-end through HTTP against a real Postgres with pgvector.

The model and the embedder are test doubles; everything else (SQL, hybrid
search, ingest pipeline, SSE stream) is the production code path.
Run with: TEST_DATABASE_URL=postgresql://meetings:meetings@localhost:5433/meetings_test uv run pytest -m integration
"""

import json
import os

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.container import Container
from app.db import Database
from app.domain import ActionItem, Decision, MeetingInsights
from app.ingest.service import SAMPLE_DIR
from app.llm.base import LLMError
from app.main import create_app
from tests.fakes import HashEmbedder, ScriptedChatModel, StaticExtractor, text_turn, tool_turn

DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL is not set"),
]

DISCOVERY = (SAMPLE_DIR / "01_client_discovery.txt").read_text()
INSIGHTS = MeetingInsights(
    summary="Discovery for the adherence pilot.",
    topics=["Pilot scope"],
    decisions=[Decision("The pilot uses SMS only.", 336)],
    action_items=[ActionItem("Send the approved leaflet.", "Laura Chen", "October 9", 689)],
)


def make_client(chat_turns=None, extractor=None) -> TestClient:
    settings = Settings(database_url=DATABASE_URL, anthropic_api_key=None, _env_file=None)
    chat_model = ScriptedChatModel(chat_turns) if chat_turns is not None else None
    container = Container.build(settings, Database(DATABASE_URL), HashEmbedder(), chat_model, extractor)
    return TestClient(create_app(container))


@pytest.fixture(autouse=True)
def clean_database():
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        exists = conn.execute("SELECT to_regclass('public.meetings')").fetchone()[0]
        if exists:
            conn.execute("TRUNCATE meetings, chat_traces CASCADE")
    yield


def upload(client: TestClient, text: str = DISCOVERY, name: str = "discovery.txt") -> str:
    response = client.post("/api/meetings", files={"file": (name, text, "text/plain")})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def sse_events(response) -> list[dict]:
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_upload_makes_a_meeting_searchable_and_extracts_insights():
    with make_client(extractor=StaticExtractor(INSIGHTS)) as client:
        meeting_id = upload(client)

        (listed,) = client.get("/api/meetings").json()
        assert listed["title"] == "Client Discovery - Medication Adherence Companion"
        assert listed["status"] == "ready"
        assert (listed["decision_count"], listed["action_item_count"]) == (1, 1)

        meeting = client.get(f"/api/meetings/{meeting_id}").json()
        assert meeting["participants"] == ["Priya Nair", "Daniel Okafor", "Laura Chen", "Marcus Reid"]
        assert len(meeting["utterances"]) == 40
        decision = next(i for i in meeting["insights"] if i["kind"] == "decision")
        assert decision["chunk_id"] is not None  # linked to a chunk, so it can be cited

        results = client.post("/api/search", json={"query": "pilot budget dollars approved"}).json()["results"]
        assert any("one hundred and eighty thousand dollars" in r["text"] for r in results[:3])


def test_insight_links_point_at_the_chunk_covering_the_timestamp():
    with make_client(extractor=StaticExtractor(INSIGHTS)) as client:
        meeting = client.get(f"/api/meetings/{upload(client)}").json()
        action = next(i for i in meeting["insights"] if i["kind"] == "action_item")
        hits = client.post("/api/search", json={"query": "send both PDFs leaflet Friday", "top_k": 20}).json()[
            "results"
        ]
        chunk = next(r for r in hits if r["id"] == f"c{action['chunk_id']}")
        assert chunk["start_seconds"] <= 689 <= chunk["end_seconds"]
        assert "I will send both PDFs" in chunk["text"]


def test_search_filters_by_speaker_and_meeting_and_supports_each_mode():
    with make_client() as client:
        first = upload(client)
        second = upload(client, (SAMPLE_DIR / "02_architecture_review.txt").read_text(), "arch.txt")

        scoped = client.post("/api/search", json={"query": "budget", "meeting_id": second, "top_k": 20}).json()
        assert scoped["results"] and {r["meeting_id"] for r in scoped["results"]} == {second}

        by_speaker = client.post("/api/search", json={"query": "leaflet", "speaker": "laura", "top_k": 20}).json()
        assert by_speaker["results"] and all("Laura Chen" in r["speakers"] for r in by_speaker["results"])
        assert {r["meeting_id"] for r in by_speaker["results"]} == {first}

        for mode in ("vector", "keyword", "hybrid"):
            results = client.post("/api/search", json={"query": "Twilio SMS provider", "mode": mode}).json()["results"]
            # The hashing test embedder is crude, so only require the passage to be retrieved.
            assert any("Twilio" in r["text"] for r in results), mode

        stopwords_only = client.post("/api/search", json={"query": "the of and", "mode": "keyword"}).json()
        assert stopwords_only["results"] == []


def test_extraction_failure_leaves_the_meeting_searchable():
    with make_client(extractor=StaticExtractor(error=LLMError("The model is rate limited right now."))) as client:
        upload(client)
        (listed,) = client.get("/api/meetings").json()
        assert listed["status"] == "insights_failed"
        assert listed["status_detail"] == "The model is rate limited right now."
        assert client.post("/api/search", json={"query": "injection anxiety"}).json()["results"]


def test_without_a_model_uploads_work_and_chat_says_why_it_cannot():
    with make_client() as client:
        upload(client)
        assert client.get("/api/meetings").json()[0]["status"] == "insights_skipped"
        assert client.get("/api/config").json()["llm_configured"] is False
        response = client.post("/api/chat", json={"question": "What was decided?"})
        assert response.status_code == 503
        assert "ANTHROPIC_API_KEY" in response.json()["detail"]


def test_chat_streams_a_cited_answer_and_accepts_feedback():
    search = ("search_transcripts", {"query": "pilot budget dollars approved", "meeting_id": None, "speaker": None})
    with make_client(chat_turns=[tool_turn(search), text_turn("placeholder")]) as client:
        meeting_id = upload(client)
        top = client.post("/api/search", json={"query": "pilot budget dollars approved"}).json()["results"][0]
        # Now that the chunk id is known, script the model to cite it.
        client.app.state.container.chat._model._turns[1] = text_turn(f"The budget is $180,000 [{top['id']}].")

        response = client.post("/api/chat", json={"question": "What is the pilot budget?", "meeting_id": meeting_id})
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        events = sse_events(response)

        assert [e["type"] for e in events if e["type"] != "token"] == ["reset", "status", "citations", "done"]
        (citation,) = next(e for e in events if e["type"] == "citations")["citations"]
        assert citation["id"] == top["id"] and citation["meeting_id"] == meeting_id
        done = events[-1]

        assert client.post("/api/feedback", json={"trace_id": done["trace_id"], "rating": 1}).status_code == 204
        with psycopg.connect(DATABASE_URL) as conn:
            row = conn.execute("SELECT question, rating, cited_ids FROM chat_traces").fetchone()
        assert row == ("What is the pilot budget?", 1, [int(top["id"][1:])])


def test_input_guardrails():
    with make_client(chat_turns=[]) as client:
        not_a_transcript = client.post("/api/meetings", files={"file": ("notes.txt", "just prose", "text/plain")})
        assert not_a_transcript.status_code == 422 and "Expected lines like" in not_a_transcript.json()["detail"]

        binary = client.post("/api/meetings", files={"file": ("a.bin", b"\xff\xfe\x00", "application/octet-stream")})
        assert binary.status_code == 422

        too_big = client.post("/api/meetings", files={"file": ("big.txt", "x" * 2_000_001, "text/plain")})
        assert too_big.status_code == 413

        assert client.post("/api/chat", json={"question": "x" * 2001}).status_code == 422
        assert client.post("/api/chat", json={"question": ""}).status_code == 422
        assert client.post("/api/chat", json={"question": "hi", "meeting_id": "not-a-uuid"}).status_code == 404
        assert client.get("/api/meetings/not-a-uuid").status_code == 404


def test_sample_loader_is_idempotent_and_delete_cascades():
    with make_client() as client:
        assert len(client.post("/api/meetings/samples").json()["loaded"]) == 3
        assert client.post("/api/meetings/samples").json()["loaded"] == []

        meetings = client.get("/api/meetings").json()
        assert [m["meeting_date"] for m in meetings] == ["2026-11-03", "2026-10-20", "2026-10-06"]

        assert client.delete(f"/api/meetings/{meetings[0]['id']}").status_code == 204
        assert client.delete(f"/api/meetings/{meetings[0]['id']}").status_code == 404
        with psycopg.connect(DATABASE_URL) as conn:
            orphans = conn.execute(
                "SELECT count(*) FROM chunks WHERE meeting_id = %s", (meetings[0]["id"],)
            ).fetchone()[0]
        assert orphans == 0
