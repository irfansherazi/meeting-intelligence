"""Postgres access. All SQL lives here so the rest of the app stays storage-agnostic."""

import json
from pathlib import Path
from typing import Any
from uuid import UUID

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.domain import Chunk, MeetingInsights, ParsedTranscript, RetrievedChunk

_SCHEMA = Path(__file__).with_name("schema.sql").read_text()

_CHUNK_COLUMNS = """
    c.id, c.meeting_id::text AS meeting_id, m.title AS meeting_title, m.meeting_date,
    c.start_seconds, c.end_seconds, c.speakers, c.text
"""


def _vector(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.7f}" for v in values) + "]"


def _to_chunk(row: dict[str, Any], score: float = 0.0) -> RetrievedChunk:
    return RetrievedChunk(
        id=row["id"],
        meeting_id=row["meeting_id"],
        meeting_title=row["meeting_title"],
        meeting_date=row["meeting_date"],
        start_seconds=row["start_seconds"],
        end_seconds=row["end_seconds"],
        speakers=row["speakers"],
        text=row["text"],
        score=score,
    )


class Database:
    def __init__(self, url: str) -> None:
        self._pool = AsyncConnectionPool(url, open=False, kwargs={"row_factory": dict_row}, min_size=1, max_size=10)

    async def open(self) -> None:
        await self._pool.open(wait=True)
        async with self._pool.connection() as conn:
            await conn.execute(_SCHEMA)

    async def close(self) -> None:
        await self._pool.close()

    async def ping(self) -> bool:
        async with self._pool.connection() as conn:
            await conn.execute("SELECT 1")
        return True

    # ---- meetings -----------------------------------------------------------------

    async def insert_meeting(
        self,
        title: str,
        transcript: ParsedTranscript,
        chunks: list[Chunk],
        embeddings: list[list[float]],
    ) -> str:
        """Insert a meeting with its utterances and chunks in one transaction."""
        async with self._pool.connection() as conn, conn.transaction():
            cur = await conn.execute(
                """INSERT INTO meetings (title, meeting_date, participants, duration_seconds)
                   VALUES (%s, %s, %s, %s) RETURNING id::text AS id""",
                (title, transcript.meeting_date, transcript.participants, transcript.duration_seconds),
            )
            meeting_id = (await cur.fetchone())["id"]
            async with conn.cursor() as batch:
                await batch.executemany(
                    """INSERT INTO utterances (meeting_id, idx, speaker, start_seconds, text)
                       VALUES (%s, %s, %s, %s, %s)""",
                    [(meeting_id, u.index, u.speaker, u.start_seconds, u.text) for u in transcript.utterances],
                )
                await batch.executemany(
                    """INSERT INTO chunks (meeting_id, idx, start_seconds, end_seconds, speakers, text, embedding)
                       VALUES (%s, %s, %s, %s, %s, %s, %s::vector)""",
                    [
                        (meeting_id, c.index, c.start_seconds, c.end_seconds, c.speakers, c.text, _vector(e))
                        for c, e in zip(chunks, embeddings, strict=True)
                    ],
                )
        return meeting_id

    async def set_status(self, meeting_id: str, status: str, detail: str | None = None) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "UPDATE meetings SET status = %s, status_detail = %s WHERE id = %s", (status, detail, meeting_id)
            )

    async def save_insights(self, meeting_id: str, insights: MeetingInsights) -> None:
        async with self._pool.connection() as conn, conn.transaction():
            await conn.execute("DELETE FROM insights WHERE meeting_id = %s", (meeting_id,))
            rows = [("decision", d.text, None, None, d.start_seconds) for d in insights.decisions] + [
                ("action_item", a.task, a.owner, a.due, a.start_seconds) for a in insights.action_items
            ]
            for kind, text, owner, due, start in rows:
                # Link each item to the chunk that covers its timestamp, so it can be cited.
                await conn.execute(
                    """INSERT INTO insights (meeting_id, kind, text, owner, due, start_seconds, chunk_id)
                       VALUES (%(m)s, %(kind)s, %(text)s, %(owner)s, %(due)s, %(start)s,
                               (SELECT id FROM chunks WHERE meeting_id = %(m)s
                                ORDER BY (start_seconds <= %(start)s) DESC, abs(start_seconds - %(start)s), idx DESC
                                LIMIT 1))""",
                    {"m": meeting_id, "kind": kind, "text": text, "owner": owner, "due": due, "start": start},
                )
            await conn.execute(
                "UPDATE meetings SET summary = %s, topics = %s, status = 'ready', status_detail = NULL WHERE id = %s",
                (insights.summary, insights.topics, meeting_id),
            )

    async def list_meetings(self) -> list[dict[str, Any]]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """SELECT m.id::text AS id, m.title, m.meeting_date, m.participants, m.duration_seconds,
                          m.summary, m.topics, m.status, m.status_detail, m.created_at,
                          count(*) FILTER (WHERE i.kind = 'decision') AS decision_count,
                          count(*) FILTER (WHERE i.kind = 'action_item') AS action_item_count
                   FROM meetings m LEFT JOIN insights i ON i.meeting_id = m.id
                   GROUP BY m.id
                   ORDER BY m.meeting_date DESC NULLS LAST, m.created_at DESC"""
            )
            return await cur.fetchall()

    async def get_meeting(self, meeting_id: str) -> dict[str, Any] | None:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """SELECT id::text AS id, title, meeting_date, participants, duration_seconds, summary, topics,
                          status, status_detail, created_at
                   FROM meetings WHERE id = %s""",
                (meeting_id,),
            )
            meeting = await cur.fetchone()
            if meeting is None:
                return None
            cur = await conn.execute(
                "SELECT idx, speaker, start_seconds, text FROM utterances WHERE meeting_id = %s ORDER BY idx",
                (meeting_id,),
            )
            meeting["utterances"] = await cur.fetchall()
            meeting["insights"] = await self.list_insights(meeting_id=meeting_id)
            return meeting

    async def meeting_text(self, meeting_id: str) -> list[dict[str, Any]]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT idx, speaker, start_seconds, text FROM utterances WHERE meeting_id = %s ORDER BY idx",
                (meeting_id,),
            )
            return await cur.fetchall()

    async def delete_meeting(self, meeting_id: str) -> bool:
        async with self._pool.connection() as conn:
            cur = await conn.execute("DELETE FROM meetings WHERE id = %s", (meeting_id,))
            return cur.rowcount > 0

    async def title_exists(self, title: str) -> bool:
        async with self._pool.connection() as conn:
            cur = await conn.execute("SELECT 1 FROM meetings WHERE title = %s LIMIT 1", (title,))
            return await cur.fetchone() is not None

    # ---- insights -----------------------------------------------------------------

    async def list_insights(
        self, kind: str | None = None, meeting_id: str | None = None, owner: str | None = None
    ) -> list[dict[str, Any]]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """SELECT i.id, i.kind, i.text, i.owner, i.due, i.start_seconds, i.chunk_id,
                          i.meeting_id::text AS meeting_id, m.title AS meeting_title, m.meeting_date
                   FROM insights i JOIN meetings m ON m.id = i.meeting_id
                   WHERE (%(kind)s::text IS NULL OR i.kind = %(kind)s)
                     AND (%(meeting)s::uuid IS NULL OR i.meeting_id = %(meeting)s::uuid)
                     AND (%(owner)s::text IS NULL OR i.owner ILIKE %(owner)s)
                   ORDER BY m.meeting_date NULLS LAST, i.start_seconds, i.id""",
                {"kind": kind, "meeting": meeting_id, "owner": f"%{owner}%" if owner else None},
            )
            return await cur.fetchall()

    # ---- retrieval ----------------------------------------------------------------

    _FILTERS = """
        (%(meeting)s::uuid IS NULL OR c.meeting_id = %(meeting)s::uuid)
        AND (%(speaker)s::text IS NULL OR EXISTS (SELECT 1 FROM unnest(c.speakers) s WHERE s ILIKE %(speaker)s))
    """

    async def vector_search(
        self, embedding: list[float], limit: int, meeting_id: str | None = None, speaker: str | None = None
    ) -> list[int]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                f"""SELECT c.id FROM chunks c WHERE {self._FILTERS}
                    ORDER BY c.embedding <=> %(vec)s::vector LIMIT %(limit)s""",
                {"vec": _vector(embedding), "limit": limit, "meeting": meeting_id, "speaker": _like(speaker)},
            )
            return [row["id"] for row in await cur.fetchall()]

    async def keyword_search(
        self, query: str, limit: int, meeting_id: str | None = None, speaker: str | None = None
    ) -> list[int]:
        # plainto_tsquery ANDs every term, which returns nothing for a natural-language
        # question. Rewriting & to | turns it into "any of these terms", ranked by cover density.
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                f"""WITH q AS (
                        SELECT NULLIF(
                            replace(plainto_tsquery('english', %(query)s)::text, '&', '|'), ''
                        )::tsquery AS tsq
                    )
                    SELECT c.id FROM chunks c, q
                    WHERE q.tsq IS NOT NULL AND c.tsv @@ q.tsq AND {self._FILTERS}
                    ORDER BY ts_rank_cd(c.tsv, q.tsq) DESC, c.id LIMIT %(limit)s""",
                {"query": query, "limit": limit, "meeting": meeting_id, "speaker": _like(speaker)},
            )
            return [row["id"] for row in await cur.fetchall()]

    async def get_chunks(self, ids: list[int]) -> dict[int, RetrievedChunk]:
        if not ids:
            return {}
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                f"SELECT {_CHUNK_COLUMNS} FROM chunks c JOIN meetings m ON m.id = c.meeting_id WHERE c.id = ANY(%s)",
                (ids,),
            )
            return {row["id"]: _to_chunk(row) for row in await cur.fetchall()}

    # ---- traces -------------------------------------------------------------------

    async def save_trace(self, trace: dict[str, Any]) -> str:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """INSERT INTO chat_traces (question, answer, scope_meeting, model, tool_calls, retrieved_ids,
                                            cited_ids, invalid_citations, input_tokens, output_tokens,
                                            latency_ms, stop_reason)
                   VALUES (%(question)s, %(answer)s, %(scope_meeting)s, %(model)s, %(tool_calls)s::jsonb,
                           %(retrieved_ids)s, %(cited_ids)s, %(invalid_citations)s, %(input_tokens)s,
                           %(output_tokens)s, %(latency_ms)s, %(stop_reason)s)
                   RETURNING id::text AS id""",
                {**trace, "tool_calls": json.dumps(trace["tool_calls"])},
            )
            return (await cur.fetchone())["id"]

    async def rate_trace(self, trace_id: str, rating: int) -> bool:
        async with self._pool.connection() as conn:
            cur = await conn.execute("UPDATE chat_traces SET rating = %s WHERE id = %s", (rating, trace_id))
            return cur.rowcount > 0


def _like(value: str | None) -> str | None:
    return f"%{value}%" if value else None


def is_uuid(value: str) -> bool:
    try:
        UUID(value)
    except (ValueError, TypeError):
        return False
    return True
