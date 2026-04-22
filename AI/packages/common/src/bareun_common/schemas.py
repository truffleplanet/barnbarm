"""Canonical I/O contracts for the G2P → TTS → ASR → Scoring → Feedback pipeline.

Each module consumes and produces these types; the serving layer imports them
so request/response shapes stay aligned with training code.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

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
