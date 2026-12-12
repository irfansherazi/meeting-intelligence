"""Parse a plain-text transcript with speaker labels and timestamps.

Supported utterance line shapes:
    [00:01:15] Priya Nair: text
    00:01:15 Priya Nair: text
    Priya Nair (00:01:15): text
Optional `Title:`, `Date:` and `Participants:` header lines may precede the
first utterance. Lines that match none of the shapes continue the previous
utterance, so wrapped paragraphs survive.
"""

import re
from datetime import date

from app.domain import ParsedTranscript, Utterance, parse_timestamp

_TS = r"\d{1,2}:\d{2}(?::\d{2})?"
_SPEAKER = r"[^:\[\]()]{1,80}?"
_LINE_PATTERNS = [
    re.compile(rf"^\[(?P<ts>{_TS})\]\s*(?P<speaker>{_SPEAKER})\s*:\s*(?P<text>.*)$"),
    re.compile(rf"^(?P<ts>{_TS})\s+(?P<speaker>{_SPEAKER})\s*:\s*(?P<text>.*)$"),
    re.compile(rf"^(?P<speaker>{_SPEAKER})\s*[(\[](?P<ts>{_TS})[)\]]\s*:\s*(?P<text>.*)$"),
]
_HEADER = re.compile(r"^(?P<key>title|date|participants|attendees)\s*:\s*(?P<value>.+)$", re.I)


class TranscriptParseError(ValueError):
    """The text does not look like a timestamped, speaker-labelled transcript."""


def parse_transcript(raw: str) -> ParsedTranscript:
    title: str | None = None
    meeting_date: date | None = None
    participants: list[str] = []
    utterances: list[Utterance] = []

    for line in raw.replace("\r\n", "\n").split("\n"):
        line = line.strip()
        if not line:
            continue

        match = _match_utterance(line)
        if match:
            utterances.append(
                Utterance(
                    index=len(utterances),
                    speaker=match["speaker"].strip(),
                    start_seconds=parse_timestamp(match["ts"]),
                    text=match["text"].strip(),
                )
            )
            continue

        if not utterances:
            header = _HEADER.match(line)
            if header:
                key, value = header["key"].lower(), header["value"].strip()
                if key == "title":
                    title = value
                elif key == "date":
                    meeting_date = _parse_date(value)
                else:
                    participants = [p.strip() for p in re.split(r"[,;]", value) if p.strip()]
            continue

        # Continuation of the previous utterance.
        last = utterances[-1]
        utterances[-1] = Utterance(last.index, last.speaker, last.start_seconds, f"{last.text} {line}".strip())

    utterances = [u for u in utterances if u.text]
    if not utterances:
        raise TranscriptParseError(
            "No utterances found. Expected lines like '[00:01:15] Speaker Name: what they said'."
        )

    if not participants:
        participants = list(dict.fromkeys(u.speaker for u in utterances))

    return ParsedTranscript(title, meeting_date, participants, utterances)


def _match_utterance(line: str) -> re.Match[str] | None:
    for pattern in _LINE_PATTERNS:
        match = pattern.match(line)
        if match:
            return match
    return None


def _parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None
