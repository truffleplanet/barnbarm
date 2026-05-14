"""Transport-agnostic request/response models.

`SpeechRequest` is what callers (Kafka consumer / HTTP handler / RunPod
handler) hand to ``pipeline.process_speech_request``. It mirrors the
Kafka `speech_request` payload published by BE/ai-service; new transports
can build it from whatever wire format they consume.

`SpeechResponse` matches the `speech_response` contract pinned in
[AI/docs/be-ai-contract.md](../../../../../AI/docs/be-ai-contract.md):
``{jobId, wordResults}`` with `WordPronunciationResult` and `WordFeedback`
identical in shape to BE/ai-service/app/models/speech.py.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class SpeechRequest(BaseModel):
    """Inbound payload from BE/ai-service (any transport)."""

    jobId: str
    inputText: str
    # Base64-encoded WAV bytes. Producers in ai-service publish to Kafka
    # in this form (see BE/ai-service/app/services/speech_service.py).
    audio: str
    # Optional learner L1 — values mirror BE's NationalCode enum names:
    # "CHINA" / "JAPAN" / "VIETNAM". When absent we fall back to
    # settings.default_l1 — None disables L1 attach.
    l1: str | None = None
    # Optional analysisType (carried by pronunciation_router but not used
    # by the model). Reserved so adapters can route variants later.
    analysisType: str | None = None


class WordFeedback(BaseModel):
    type: str
    content: str


class WordPronunciationResult(BaseModel):
    original: str
    standardPronunciation: str
    userPronunciation: str
    isCorrect: bool
    feedback: list[WordFeedback] = Field(default_factory=list)


class SpeechResponse(BaseModel):
    jobId: str
    wordResults: list[WordPronunciationResult] = Field(default_factory=list)
