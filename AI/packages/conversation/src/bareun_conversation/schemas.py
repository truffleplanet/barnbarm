"""Conversation tutor I/O contracts.

These types are local to the conversation module for now. When the FastAPI
ai-service wraps this feature, promote them to `bareun_common.schemas` so the
core-service shares the same contract (mirrors how `FeedbackResult` is shared
today).
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Scenario(BaseModel):
    """Roleplay scenario seeding a tutor conversation."""

    id: str
    topic: str
    situation: str
    opening_question: str  # First Korean line shown to the user (no LLM call).


class TutorEvalResult(BaseModel):
    """Per-turn JSON the model is forced to emit. Mirrors the system prompt's
    [Output JSON Format]."""

    score: int = Field(ge=0, le=100)
    description: str  # Korean feedback
    next_question: str  # Korean role-play continuation


class TutorTurn(BaseModel):
    """One user→tutor exchange after the opening turn."""

    user_text: str
    result: TutorEvalResult


class TutorState(BaseModel):
    """In-memory session state. Not persisted in this iteration."""

    session_id: str
    scenario: Scenario
    turns: list[TutorTurn] = Field(default_factory=list)
    # OpenAI-style messages list, kept verbatim so the next API call is a
    # straight append + send. Assistant turns are stored as the model's raw
    # JSON string to preserve the on-the-wire format across turns.
    messages: list[dict] = Field(default_factory=list)
