"""Embedding port and its local ONNX implementation."""

from typing import Protocol

import anyio


class Embedder(Protocol):
    dimensions: int

    async def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


class FastEmbedEmbedder:
    """bge-small-en-v1.5 through fastembed. CPU-only, no network at query time."""

    def __init__(self, model_name: str, dimensions: int) -> None:
        from fastembed import TextEmbedding  # heavy import, keep it lazy

        self._model = TextEmbedding(model_name)
        self.dimensions = dimensions

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return await anyio.to_thread.run_sync(lambda: [v.tolist() for v in self._model.passage_embed(texts)])

    async def embed_query(self, text: str) -> list[float]:
        return await anyio.to_thread.run_sync(lambda: next(iter(self._model.query_embed(text))).tolist())
