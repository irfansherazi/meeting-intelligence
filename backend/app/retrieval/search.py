"""Hybrid retrieval: dense vectors plus Postgres full-text search, fused by rank."""

from dataclasses import replace
from typing import Protocol

from app.domain import RetrievedChunk
from app.retrieval.embedder import Embedder
from app.retrieval.fusion import reciprocal_rank_fusion


class ChunkStore(Protocol):
    async def vector_search(
        self, embedding: list[float], limit: int, meeting_id: str | None = None, speaker: str | None = None
    ) -> list[int]: ...

    async def keyword_search(
        self, query: str, limit: int, meeting_id: str | None = None, speaker: str | None = None
    ) -> list[int]: ...

    async def get_chunks(self, ids: list[int]) -> dict[int, RetrievedChunk]: ...


class HybridRetriever:
    def __init__(self, store: ChunkStore, embedder: Embedder, candidates: int = 20, rrf_k: int = 60) -> None:
        self._store = store
        self._embedder = embedder
        self._candidates = candidates
        self._rrf_k = rrf_k

    async def search(
        self,
        query: str,
        top_k: int = 6,
        meeting_id: str | None = None,
        speaker: str | None = None,
        mode: str = "hybrid",
    ) -> list[RetrievedChunk]:
        """`mode` exists so the eval harness can compare vector, keyword and hybrid."""
        rankings: list[list[int]] = []
        if mode in ("hybrid", "vector"):
            embedding = await self._embedder.embed_query(query)
            rankings.append(await self._store.vector_search(embedding, self._candidates, meeting_id, speaker))
        if mode in ("hybrid", "keyword"):
            rankings.append(await self._store.keyword_search(query, self._candidates, meeting_id, speaker))

        fused = reciprocal_rank_fusion(rankings, self._rrf_k)[:top_k]
        chunks = await self._store.get_chunks([chunk_id for chunk_id, _ in fused])
        return [replace(chunks[chunk_id], score=score) for chunk_id, score in fused if chunk_id in chunks]
