"""Canonical I/O contracts for the G2P → TTS → ASR → Scoring → Feedback pipeline.

Each module consumes and produces these types; the serving layer imports them
so request/response shapes stay aligned with training code.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from bareun_common.taxonomy import (
    ConsonantSubdomain,
    ErrorDomain,
    ErrorForm,
    InsertionKind,
    L1Signature,
    OmissionPosition,
    PhonologicalProcess,
    ReadingPerformanceError,
    UtteranceType,
    VowelSubdomain,
)

# ---------- G2P ----------


class RuleTrace(BaseModel):
    """A standard pronunciation rule applied during grapheme-to-phoneme conversion."""

    rule_id: str  # "제18항"
    name: str  # "비음화"
    before: str  # "ㄱ+ㄴ"
    after: str  # "ㅇ+ㄴ"
    char_span: tuple[int, int]


class G2PResult(BaseModel):
    text: str
    phoneme_seq: str  # TTS input, jamo-separated — "ㄱㅜㅇ ㄴㅣㅂ"
    pronunciation: str  # UI display — "궁닙구거원"
    rule_traces: list[RuleTrace] = Field(default_factory=list)


# ---------- TTS ----------


class TTSRequest(BaseModel):
    phoneme_seq: str
    voice_id: str | None = None


class TTSResult(BaseModel):
    audio_path: str
    sample_rate: int = 22050
    char_alignment: list[tuple[int, float, float]] | None = None  # (char_idx, start_s, end_s)


# ---------- ASR ----------


class PhonemeTimestamp(BaseModel):
    phoneme: str
    start: float  # seconds
    end: float


class ASRResult(BaseModel):
    phoneme_tokens: list[str]
    logits_path: str  # saved (T, V) CTC logits on disk — avoid carrying ndarray in response
    timestamps: list[PhonemeTimestamp]
    vocab_version: str
    # Per-emission softmax probability of each token at its emission frame
    # (length == len(phoneme_tokens)). Used by scoring to gate low-confidence
    # diagnoses; empty list means the recognizer didn't compute it.
    phoneme_posteriors: list[float] = Field(default_factory=list)
    # Surface 한글 reconstruction of ``phoneme_tokens`` for direct display.
    # Recognizer itself does NOT populate this — the pipeline layer fills it
    # by calling ``bareun_g2p.k_sampa_inverse.ksampa_to_hangul`` (WS2 task).
    # Empty string when reconstruction is unavailable. Word-level slicing for
    # ``WordPronunciationResult.userPronunciation`` is performed downstream in
    # ``BE/speech-worker/app/adapters/feedback_adapter.py``.
    recognized_text: str = ""


# ---------- Alignment + Scoring ----------


class GopScore(BaseModel):
    phoneme: str
    score: float  # 0.0 ~ 1.0
    label: str  # "correct" | "mispronounced" | "missing" | ...


class PronErrorEvent(BaseModel):
    type: str  # "substitution" | "insertion" | "deletion"
    canonical: str | None
    realized: str | None
    time: tuple[float, float]


class ScoringResult(BaseModel):
    gop_scores: list[GopScore]
    errors: list[PronErrorEvent]
    timestamps: list[PhonemeTimestamp]


# ---------- Feedback ----------


class FeedbackMessage(BaseModel):
    text: str  # Korean feedback sentence
    severity: str  # "info" | "warn" | "error"
    # ---- Diagnosis context (WS0 contract) ----
    # All optional and unset by current ``bareun_feedback.builder``;
    # WS3 will populate them at message-construction time so downstream
    # consumers (ai-service LLM prompt, FE) can reason about what caused
    # the message without re-running diagnosis. Keep them ``None`` here
    # to preserve backward-compatibility with existing serialized payloads.
    error_form: ErrorForm | None = None
    error_domain: ErrorDomain | None = None
    l1_signature: L1Signature | None = None
    phonological_process: PhonologicalProcess | None = None
    # Surface canonical / realized phoneme (or jamo) at the diagnosed
    # position — what the speaker should have said vs. what they did say.
    # Filled by the feedback builder when the underlying DiagnosedError has
    # an op with canon/realized; left ``None`` for utterance-level messages
    # (reading-performance notices etc.).
    canonical: str | None = None
    realized: str | None = None
    # ASR posterior at the realized phoneme's emission frame, propagated
    # from ``DiagnosedError.asr_posterior``. Used by the LLM prompt to
    # weight how confident the underlying acoustic evidence is.
    posterior: float | None = None


class HighlightSpan(BaseModel):
    char_start: int
    char_end: int
    kind: str  # "mispronounced" | "missing" | "rule_applied"


class DrillPair(BaseModel):
    canonical: str
    realized: str
    example_words: list[str] = Field(default_factory=list)


class FeedbackResult(BaseModel):
    messages: list[FeedbackMessage]
    highlights: list[HighlightSpan]
    drills: list[DrillPair]


# ---------- Forced alignment (ASR → Scoring contract) ----------


class ForcedAlignSpan(BaseModel):
    """One canonical phoneme's CTC forced-alignment result.

    ``score`` is the mean log-probability (log-softmax) of the canonical token
    across its assigned frame span. Range: (−∞, 0); closer to 0 means better
    acoustic fit. Values below roughly −1.5 indicate the canonical phoneme was
    acoustically marginal in that span — i.e. the learner produced a distorted
    variant rather than a clean categorical realization.

    Produced by ``bareun_asr.forced_align.ctc_forced_align``; consumed by
    ``bareun_scoring.diagnosis.diagnose_utterance`` for DISTORTION tagging.
    """

    phoneme: str
    start_frame: int
    end_frame: int  # exclusive
    score: float  # mean log-prob of canonical token; higher (closer to 0) = better


# ---------- Diagnosis tags (Part III integrated tagging) ----------


class DiagnosisTags(BaseModel):
    """Per-error diagnosis tag set, mirroring Part III of
    docs/음운변화, 조음장애 유형 정의.md.

    A `READING_PERFORMANCE` utterance carries `reading_performance` and
    skips pronunciation analysis; a `VALID_ATTEMPT` utterance carries
    `error_form` / `error_domain` (and optionally process/L1/sub-tags).
    """

    utterance_type: UtteranceType
    reading_performance: ReadingPerformanceError | None = None

    phonological_process: PhonologicalProcess | None = None
    error_form: ErrorForm | None = None
    error_domain: ErrorDomain | None = None
    l1_signature: L1Signature | None = None

    omission_position: OmissionPosition | None = None
    insertion_kind: InsertionKind | None = None
    consonant_subdomain: ConsonantSubdomain | None = None
    vowel_subdomain: VowelSubdomain | None = None
