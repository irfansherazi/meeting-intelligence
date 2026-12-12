"""Speaker-turn-aware chunking.

A chunk is a run of whole utterances, so a retrieved chunk always reads as a
piece of conversation with its speakers and timestamps intact. We never cut in
the middle of a speaker turn unless a single turn is longer than a whole chunk,
in which case it is split on sentence boundaries first.
"""

import re

from app.domain import Chunk, Utterance, format_timestamp

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def chunk_utterances(
    utterances: list[Utterance],
    target_words: int = 180,
    overlap_utterances: int = 1,
) -> list[Chunk]:
    if target_words <= 0:
        raise ValueError("target_words must be positive")
    pieces = _split_long_utterances(utterances, target_words)
    if not pieces:
        return []

    chunks: list[Chunk] = []
    start = 0
    while start < len(pieces):
        end = start
        words = 0
        while end < len(pieces) and (words == 0 or words + _words(pieces[end]) <= target_words):
            words += _words(pieces[end])
            end += 1

        group = pieces[start:end]
        next_start = pieces[end].start_seconds if end < len(pieces) else group[-1].start_seconds
        chunks.append(
            Chunk(
                index=len(chunks),
                start_seconds=group[0].start_seconds,
                end_seconds=next_start,
                speakers=list(dict.fromkeys(u.speaker for u in group)),
                text="\n".join(render_utterance(u) for u in group),
            )
        )
        if end >= len(pieces):
            break
        # Step back to overlap, but always make forward progress.
        start = max(end - overlap_utterances, start + 1)

    return chunks


def render_utterance(utterance: Utterance) -> str:
    return f"[{format_timestamp(utterance.start_seconds)}] {utterance.speaker}: {utterance.text}"


def _words(utterance: Utterance) -> int:
    return len(utterance.text.split())


def _split_long_utterances(utterances: list[Utterance], target_words: int) -> list[Utterance]:
    pieces: list[Utterance] = []
    for utterance in utterances:
        if _words(utterance) <= target_words:
            pieces.append(utterance)
            continue
        current: list[str] = []
        count = 0
        for sentence in _SENTENCE_END.split(utterance.text):
            sentence_words = len(sentence.split())
            if current and count + sentence_words > target_words:
                pieces.append(Utterance(utterance.index, utterance.speaker, utterance.start_seconds, " ".join(current)))
                current, count = [], 0
            current.append(sentence)
            count += sentence_words
        if current:
            pieces.append(Utterance(utterance.index, utterance.speaker, utterance.start_seconds, " ".join(current)))
    return pieces
