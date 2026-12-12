"""Core domain types. Plain dataclasses with no framework or database imports."""

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Utterance:
    index: int
    speaker: str
    start_seconds: int
    text: str


@dataclass(frozen=True)
class ParsedTranscript:
    title: str | None
    meeting_date: date | None
    participants: list[str]
    utterances: list[Utterance]

    @property
    def duration_seconds(self) -> int:
        return self.utterances[-1].start_seconds if self.utterances else 0


@dataclass(frozen=True)
class Chunk:
    index: int
    start_seconds: int
    end_seconds: int
    speakers: list[str]
    text: str


@dataclass(frozen=True)
class RetrievedChunk:
    id: int
    meeting_id: str
    meeting_title: str
    meeting_date: date | None
    start_seconds: int
    end_seconds: int
    speakers: list[str]
    text: str
    score: float = 0.0

    @property
    def cite_id(self) -> str:
        return f"c{self.id}"


@dataclass(frozen=True)
class ActionItem:
    task: str
    owner: str | None
    due: str | None
    start_seconds: int


@dataclass(frozen=True)
class Decision:
    text: str
    start_seconds: int


@dataclass(frozen=True)
class MeetingInsights:
    summary: str
    topics: list[str] = field(default_factory=list)
    decisions: list[Decision] = field(default_factory=list)
    action_items: list[ActionItem] = field(default_factory=list)


def format_timestamp(seconds: int) -> str:
    hours, rest = divmod(max(seconds, 0), 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def parse_timestamp(value: str) -> int:
    """'MM:SS' or 'HH:MM:SS' to seconds. Raises ValueError on anything else."""
    parts = [int(p) for p in value.strip().strip("[]()").split(":")]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    raise ValueError(f"Not a timestamp: {value!r}")
