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

from typing import Any, Literal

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

    ``priorWordResults`` / ``l1`` are populated by ai-service when the
    learner already submitted at least one prior turn in the same session:

    * ``priorWordResults`` — the freshest ``wordResults`` list from the
      previous speech-worker analysis (camelCase dicts identical to what
      FE consumes). Stays as ``list[dict]`` rather than a typed model so
      the worker doesn't need to track every WS3+ optional field — we
      only read ``feedback[].l1Signature`` and
      ``phonemeResults[].l1Signature`` out of it.
    * ``l1`` — learner's L1 code (``CHINA`` / ``JAPAN`` / ``VIETNAM`` —
      same shape ``ai-service`` sends to speech-worker via
      ``speech_payload['l1']``). Used to surface the language name in
      the prompt; aggregation itself is L1-agnostic.

    Both fields are optional. When empty the worker builds the same
    prompt as before — first-turn payloads pre-weakness data continue to
    work without changes on either side.
    """

    jobId: str
    sessionId: int
    messages: list[ChatMessage] = Field(default_factory=list)
    userText: str
    priorWordResults: list[dict[str, Any]] | None = None
    l1: str | None = None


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


class DrillItem(BaseModel):
    """One minimal-pair drill recommendation for the conversation response.

    Mirrors ``BE/speech-worker/app/core/models.DrillPairResponse`` with the
    same camelCase wire names so FE can consume both speech and conversation
    drill payloads uniformly.

    Conversation-worker does not run bareun_feedback itself (no per-utterance
    scoring pipeline), so ``drills`` is populated as an empty list by default.
    When a future integration injects drill data (e.g. from a speech-worker
    result in the same session), the list is forwarded unchanged.

    Fields:
        canonical   — the target phoneme / syllable the learner should produce.
        realized    — the erroneous realization the learner produced.
        exampleWords — list of minimal-pair / contrast word examples (may be empty).
    """

    canonical: str
    realized: str
    exampleWords: list[str] = Field(default_factory=list)


class ConversationResponse(BaseModel):
    """Payload published on ``conversation_response``.

    Keys ``jobId``, ``contextEvaluation``, ``nextQuestion``, ``drills`` are
    what ai-service's ``_handle_conversation_message`` reads.
    mock-ai-worker only emits the first two; we also emit ``nextQuestion``
    because TutorSession actually produces one and FE will need it.
    ``drills`` is a strict-superset addition — absent in the mock shape,
    optional in ai-service so legacy fixtures stay compatible.
    """

    jobId: str
    contextEvaluation: TutorEvaluation
    nextQuestion: str
    drills: list[DrillItem] = Field(default_factory=list)
