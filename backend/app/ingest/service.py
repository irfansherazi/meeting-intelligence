"""Ingest pipeline: parse, chunk, embed, store, then extract insights."""

from pathlib import Path
from typing import Protocol

from app.domain import Chunk, MeetingInsights, ParsedTranscript
from app.ingest.chunker import chunk_utterances, render_utterance
from app.ingest.parser import parse_transcript
from app.llm.base import InsightExtractor, LLMError
from app.logging import get_logger
from app.retrieval.embedder import Embedder

log = get_logger(__name__)

SAMPLE_DIR = Path(__file__).resolve().parent.parent / "sample_data"


class MeetingStore(Protocol):
    async def insert_meeting(
        self, title: str, transcript: ParsedTranscript, chunks: list[Chunk], embeddings: list[list[float]]
    ) -> str: ...

    async def set_status(self, meeting_id: str, status: str, detail: str | None = None) -> None: ...

    async def save_insights(self, meeting_id: str, insights: MeetingInsights) -> None: ...

    async def title_exists(self, title: str) -> bool: ...


class IngestService:
    def __init__(
        self,
        store: MeetingStore,
        embedder: Embedder,
        extractor: InsightExtractor | None,
        target_words: int = 180,
        overlap_utterances: int = 1,
    ) -> None:
        self._store = store
        self._embedder = embedder
        self._extractor = extractor
        self._target_words = target_words
        self._overlap = overlap_utterances

    async def ingest(self, raw_text: str, fallback_title: str) -> tuple[str, ParsedTranscript]:
        """Make a transcript searchable. Raises TranscriptParseError on bad input."""
        transcript = parse_transcript(raw_text)
        title = transcript.title or fallback_title
        chunks = chunk_utterances(transcript.utterances, self._target_words, self._overlap)
        # Prefix the meeting title so a chunk carries its context into the embedding.
        embeddings = await self._embedder.embed_documents([f"{title}\n{chunk.text}" for chunk in chunks])
        meeting_id = await self._store.insert_meeting(title, transcript, chunks, embeddings)
        log.info(
            "ingest.indexed",
            meeting_id=meeting_id,
            title=title,
            utterances=len(transcript.utterances),
            chunks=len(chunks),
        )
        return meeting_id, transcript

    async def extract_insights(self, meeting_id: str, title: str, transcript: ParsedTranscript) -> None:
        """Runs after the upload response. A failure here leaves the meeting searchable."""
        if self._extractor is None:
            await self._store.set_status(meeting_id, "insights_skipped", "No model API key configured.")
            return
        text = "\n".join(render_utterance(u) for u in transcript.utterances)
        try:
            insights = await self._extractor.extract(title, text, transcript.duration_seconds)
        except LLMError as error:
            await self._store.set_status(meeting_id, "insights_failed", error.user_message)
            return
        except Exception:
            log.exception("ingest.extraction_crashed", meeting_id=meeting_id)
            await self._store.set_status(meeting_id, "insights_failed", "Unexpected error during extraction.")
            return
        await self._store.save_insights(meeting_id, insights)
        log.info(
            "ingest.insights_saved",
            meeting_id=meeting_id,
            decisions=len(insights.decisions),
            action_items=len(insights.action_items),
        )

    async def sample_transcripts(self) -> list[tuple[str, str]]:
        """Bundled samples that are not in the library yet, as (filename, text)."""
        pending = []
        for path in sorted(SAMPLE_DIR.glob("*.txt")):
            text = path.read_text()
            title = parse_transcript(text).title or path.stem
            if not await self._store.title_exists(title):
                pending.append((path.stem, text))
        return pending
