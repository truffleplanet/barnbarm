"""Conversation-worker I/O contracts.

The request shape mirrors what
``BE/ai-service/app/api/routes/conversation_router.py`` publishes today;
the response shape mirrors what
``BE/ai-service/app/kafka/consumer.py::_handle_conversation_message``
already reads — ``contextEvaluation`` + ``nextQuestion``.

These types stay local to this worker. If/when ai-service needs a
typed contract, promote them to ``bareun_common.schemas`` so core +
ai-service + worker share one source of truth (same approach used by
``FeedbackResult`` today).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class ConversationRequest(BaseModel):
    """Payload arriving on ``conversation_request``.

    ``messages`` is the OpenAI-style history kept in Redis by core-service.
    For now it starts with one ``assistant`` opening (from the DB-seeded
    question) and grows with user + assistant turns. No system prompt is
    included — the worker prepends one of its own.
    """

    jobId: str
    sessionId: int
    messages: list[ChatMessage] = Field(default_factory=list)
    userText: str


class TutorEvaluation(BaseModel):
    """Inner ``contextEvaluation`` payload.

    Field names are pinned to mock-ai-worker's existing contract
    (``BE/mock-ai-worker/app/workers/conversation_worker.py``) so this
    worker is a drop-in for the mock once FE wires the conversation API:
        score: 0-100 integer
        grade: 우수 / 좋음 / 중간 / 나쁨 (derived from score)
        feedback: 한 줄짜리 한국어 코멘트 (mock의 _CONTEXT_FEEDBACKS와 톤 동일)
    """

    score: int = Field(ge=0, le=100)
    grade: str
    feedback: str


class ConversationResponse(BaseModel):
    """Payload published on ``conversation_response``.

    Keys ``jobId``, ``contextEvaluation``, ``nextQuestion`` are exactly
    what ai-service's ``_handle_conversation_message`` reads.
    mock-ai-worker only emits the first two; we also emit ``nextQuestion``
    because TutorSession actually produces one and FE will need it.
    Strict superset of the mock shape — no breakage either direction.
    """

    jobId: str
    contextEvaluation: TutorEvaluation
    nextQuestion: str
