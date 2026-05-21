"""Canonical I/O contracts for the G2P → TTS → ASR → Scoring → Feedback pipeline.

Each module consumes and produces these types; the serving layer imports them
so request/response shapes stay aligned with training code.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from bareun_common.taxonomy import (
    ConfidenceBand,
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


# ---------- Whisper STT (BE/whisper-worker ↔ BE/ai-service via Kafka) ----------
#
# Track Q (2026-05-19): whisper-worker 가 HTTP/WS 에서 Kafka transport 로
# 영구 전환. RunPod Pod ID 변경 시마다 WHISPER_WORKER_URL 을 갱신해야 했던
# 운영 부담을 제거 — speech-worker / conversation-worker 와 동일한 패턴
# (outbound Kafka 연결만 사용) 으로 Pod 의 inbound port 의존을 끊는다.
#
# 페이로드 모양은 speech-worker 의 `SpeechRequest` 와 정합 — audio 는
# base64 inline (운영 broker 가 이미 large message 허용 중, ~1.3MB 발화).
# camelCase 필드명은 다른 worker 들과 일관성 유지를 위함.


class WhisperRequest(BaseModel):
    """Inbound payload to whisper-worker — published by ai-service to the
    ``whisper_request`` Kafka topic.

    audio 는 base64-encoded PCM/WAV 바이트 (speech-worker `SpeechRequest`
    와 같은 wire shape). sessionId / requestId 는 correlation 용 — 둘 다
    optional 이지만 운영에선 항상 채워져 들어옴.
    """

    jobId: str
    # Optional — log correlation. ai-service producer 가 contextvar 에서
    # 자동 스탬프.
    requestId: str | None = None
    # 회화 세션 id (회화 분석 plain STT 호출). 일반 STT 호출에선 비어있을 수
    # 있다 — schema 호환 위해 str | int | None 셋 다 허용.
    sessionId: str | int | None = None
    # Base64-encoded audio bytes (PCM/WAV). Producer 가 인코드 → consumer
    # 가 디코드해 transcribe_bytes 에 그대로 투입.
    audio: str
    # Whisper decoding knobs — None 이면 worker 의 settings 기본값을 사용.
    language: str | None = "ko"
    beamSize: int | None = None
    returnSegments: bool = False
    # 선택적 prompt — 회화 맥락 hint 를 worker 에 흘리고 싶을 때.
    prompt: str | None = None


class WhisperSegment(BaseModel):
    """Whisper 의 timestamp segment — return_segments=True 시 채워짐."""

    start: float
    end: float
    text: str


class WhisperResponse(BaseModel):
    """whisper-worker → ai-service, ``whisper_response`` Kafka topic.

    오류 시에도 jobId/requestId 는 echo 되어 ai-service polling 측이
    correlation 가능. ``text`` 가 빈 문자열 + ``error`` 채워지면 실패.
    """

    jobId: str
    requestId: str | None = None
    text: str = ""
    language: str = "ko"
    duration: float = 0.0
    model: str = ""
    segments: list[WhisperSegment] | None = None
    # 실패 사유 (network / decode / model / timeout 등). 정상 응답에서는 None.
    error: str | None = None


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
    # ---- Diagnosis context (WS0 contract, filled by WS3 builder) ----
    # All optional. Populated at message-construction time so downstream
    # consumers (ai-service LLM prompt, FE) can reason about what caused
    # the message without re-running diagnosis. Backward-compatible with
    # existing serialized payloads (legacy messages keep them ``None``).
    error_form: ErrorForm | None = None
    error_domain: ErrorDomain | None = None
    l1_signature: L1Signature | None = None
    phonological_process: PhonologicalProcess | None = None
    # Surface canonical / realized phoneme (or jamo) at the diagnosed
    # position — what the speaker should have said vs. what they did say.
    canonical: str | None = None
    realized: str | None = None
    # ASR posterior at the realized phoneme's emission frame, propagated
    # from ``DiagnosedError.asr_posterior``. Used by the LLM prompt to
    # weight how confident the underlying acoustic evidence is.
    posterior: float | None = None
    # Canonical syllable index (0-based) — used by ai-service to map LLM
    # outputs back to the originating word/syllable.
    syllable_index: int | None = None
    # Track-W (2026-05-19): coarse confidence band mirrored from the
    # diagnosis tags so downstream consumers can render a "less clear here"
    # hint without re-deriving the cutoff. None when no posterior was
    # available at diagnosis time.
    confidence_band: ConfidenceBand | None = None


class HighlightSpan(BaseModel):
    char_start: int
    char_end: int
    # "mispronounced" | "missing" | "rule_applied" | "low_confidence"
    # Track-W (2026-05-19) added "low_confidence" — a softer hint than
    # mispronounced/missing, for canonical-matched positions where the ASR
    # posterior is in the LOW/VERY_LOW band but no categorical error fired.
    kind: str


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
    docs/taxonomy/음운변화, 조음장애 유형 정의.md.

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

    # Track-W (2026-05-19): coarse ASR confidence at the canonical phoneme
    # position. Populated for every DiagnosedError so the LLM augmentation
    # path and FE can branch on band without re-reading the raw posterior.
    # ``None`` only when no realized posterior was supplied (legacy callers).
    confidence_band: ConfidenceBand | None = None
