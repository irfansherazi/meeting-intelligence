"""Request bodies. Limits here are the first line of input guardrails."""

from typing import Literal

from pydantic import BaseModel, Field


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    history: list[HistoryMessage] = Field(default_factory=list, max_length=40)
    meeting_id: str | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    meeting_id: str | None = None
    speaker: str | None = None
    top_k: int = Field(default=6, ge=1, le=20)
    mode: Literal["hybrid", "vector", "keyword"] = "hybrid"


class FeedbackRequest(BaseModel):
    trace_id: str
    rating: Literal[-1, 1]
