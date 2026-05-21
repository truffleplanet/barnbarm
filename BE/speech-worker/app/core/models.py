"""Transport-agnostic request/response models.

`SpeechRequest` is what callers (Kafka consumer / HTTP handler / RunPod
handler) hand to ``pipeline.process_speech_request``. It mirrors the
Kafka `speech_request` payload published by BE/ai-service; new transports
can build it from whatever wire format they consume.

`SpeechResponse` matches the `speech_response` contract pinned in
[AI/docs/contracts/be-ai-contract.md](../../../../../AI/docs/contracts/be-ai-contract.md):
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
    # WS3: 진단 컨텍스트 — 다운스트림 LLM 보강 경로(ai-service)가 분류/우선순위
    # 분기에 사용. backward compat 보장을 위해 전부 optional.
    severity: str | None = None
    syllableIndex: int | None = None
    errorForm: str | None = None
    errorDomain: str | None = None
    l1Signature: str | None = None
    phonologicalProcess: str | None = None
    canonical: str | None = None  # K-SAMPA
    realized: str | None = None
    posterior: float | None = None
    source: str | None = None  # "rule" | "llm" | "fallback"


class PhonemeResult(BaseModel):
    """One phoneme inside a word, surfaced to FE for jamo-level highlighting.

    Filled by ``BE/speech-worker/app/adapters/feedback_adapter.py`` (WS1)
    from per-error :class:`bareun_scoring.diagnosis.DiagnosedError` records.
    FE consumes the list to render jamo-level mismatch UI.
    """

    # Canonical (target) jamo or syllable fragment, e.g. "ㄴ".
    canonical: str
    # Realized jamo the learner produced. None when this phoneme was omitted
    # (no realized counterpart) — FE distinguishes omission from substitution
    # by this null.
    realized: str | None = None
    # Phoneme-level correctness. False for any non-equal alignment op or any
    # gated-in DISTORTION/SUBSTITUTION/etc. surviving WS1's filters.
    isCorrect: bool
    # 0-based index of the syllable inside the word this phoneme belongs to.
    # FE uses this to bucket phonemes per syllable for the highlight view.
    syllableIndex: int
    # ``ErrorForm.value`` when isCorrect == False — one of "SUBSTITUTION",
    # "OMISSION", "INSERTION", "DISTORTION". None for correct phonemes.
    errorForm: str | None = None
    # ``L1Signature.value`` when the diagnosed error matched a learner-L1
    # signature (e.g. "VI_CODA_LIQUID_LOSS"). None when no signature fired
    # or when the phoneme is correct.
    l1Signature: str | None = None
    # ASR posterior at the realized phoneme's emission frame (P1.8).
    # Sourced from ``DiagnosedError.asr_posterior`` — the probability that
    # the ASR model assigned to the realized token it emitted. Higher values
    # mean the model was confident about its classification; values below
    # ~0.55 indicate the diagnosis itself is uncertain.
    # None for omissions (no realized phoneme was emitted) and for any
    # utterance where posterior computation wasn't available.
    # FE renders a "확신 낮음" chip when posterior < 0.55.
    posterior: float | None = None


class ReadingPerformanceNotice(BaseModel):
    """Utterance-level notice when per-phoneme diagnosis is unavailable.

    Replaces the previous "(불명확)" sentinel: instead of overloading
    ``userPronunciation`` with a label, the cause is split out so FE can
    branch UI by ``type``. Filled by the feedback adapter when
    ``UtteranceDiagnosis.skipped_reason`` is non-None.
    """

    # Free-form reason key. Initial set: "reading_performance" (length /
    # error-rate guard fired) | "audio_off_script" (recording mismatched
    # script badly enough that per-phoneme feedback is meaningless).
    # WS1 may add more; FE should fall back to ``message`` for unknowns.
    type: str
    # Korean-localized message FE displays directly to the user.
    message: str


class WordPronunciationResult(BaseModel):
    original: str
    standardPronunciation: str
    userPronunciation: str
    isCorrect: bool
    feedback: list[WordFeedback] = Field(default_factory=list)
    # Phoneme-level diagnoses for this word (WS0 contract).
    # Filled by feedback_adapter (WS1) once per-phoneme bucketing is in place;
    # None for legacy/back-compat payloads that don't carry phoneme detail.
    phonemeResults: list[PhonemeResult] | None = None
    # Utterance-level notice attached to a word — currently only the first
    # word carries it when ``skipped_reason`` fires. None otherwise.
    notice: ReadingPerformanceNotice | None = None


class DrillPairResponse(BaseModel):
    """One minimal-pair / similar-word practice set extracted from drills.

    Mirrors ``bareun_common.schemas.DrillPair`` with camelCase wire names.
    ``exampleWords`` may be empty when no bank entry exists for the contrast.
    """

    canonical: str   # target phoneme / jamo (K-SAMPA or 한글)
    realized: str    # erroneous realization the learner produced
    exampleWords: list[str] = Field(default_factory=list)  # minimal-pair word list


class SpeechResponse(BaseModel):
    jobId: str
    wordResults: list[WordPronunciationResult] = Field(default_factory=list)
    # Utterance-level drill recommendations (added in drill-activation branch).
    # Optional so existing callers and legacy test fixtures stay compatible.
    drills: list[DrillPairResponse] | None = None
    # Track 2: request-level A/B split bucket label.
    #   "A" | "B" — when SURFACE_POLICY_AB_ENABLED=true; selected from
    #               jobId hash so the split is deterministic across retries
    #               and across worker restarts.
    #   "off"     — A/B disabled (the static surface_policy was applied).
    # ai-service echoes this back to core-service via the bookmark write
    # path so UserPractice.ab_bucket can be joined for reward analysis. The
    # field is optional / nullable for back-compat with older clients.
    abBucket: str | None = None
