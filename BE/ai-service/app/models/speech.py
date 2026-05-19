from pydantic import BaseModel, Field


class ScriptRefineRequest(BaseModel):
    inputText: str


class ScriptRefineResult(BaseModel):
    original: str
    processed: str


class PronunciationRequest(BaseModel):
    inputText: str


class PronunciationResult(BaseModel):
    original: str
    pronunciation: str


class WordFeedback(BaseModel):
    type: str
    content: str
    # WS3: 진단 컨텍스트 — FE가 분류/우선순위 분기에 사용. backward compat
    # 보장을 위해 전부 optional.
    severity: str | None = None  # "info" | "warn" | "error"
    syllableIndex: int | None = None
    errorForm: str | None = None
    errorDomain: str | None = None
    l1Signature: str | None = None
    phonologicalProcess: str | None = None
    canonical: str | None = None  # K-SAMPA at error site
    realized: str | None = None
    posterior: float | None = None
    source: str | None = None  # "rule" | "llm" | "fallback"


class PhonemeResult(BaseModel):
    """Mirror of ``BE/speech-worker/app/core/models.PhonemeResult``.

    ai-service consumes Kafka payloads produced by speech-worker; the two
    schemas must stay byte-identical so the JSON round-trips without any
    custom adapter. WS0 freezes the shape; WS4 wires the field through
    Redis/JPA so it reaches FE intact.
    """

    canonical: str
    realized: str | None = None
    # ai-service ingests LLM-augmentation inputs that may omit these (e.g. a
    # WordFeedbackContext built from a partial diagnosis). speech-worker keeps
    # them required at the producer side; here we default so partial dicts
    # don't reject. False/0 matches the "error site" usage where most callers
    # only emit phonemeResults for errors anyway.
    isCorrect: bool = False
    syllableIndex: int = 0
    errorForm: str | None = None
    l1Signature: str | None = None
    # P1.8 — ASR posterior from speech-worker; FE renders "확신 낮음" chip
    # when < 0.55. None for omissions and legacy payloads.
    posterior: float | None = None


class ReadingPerformanceNotice(BaseModel):
    """Mirror of ``BE/speech-worker/app/core/models.ReadingPerformanceNotice``."""

    type: str
    message: str


class WordPronunciationResult(BaseModel):
    original: str
    standardPronunciation: str
    userPronunciation: str
    isCorrect: bool
    feedback: list[WordFeedback]
    # WS0 optional extensions — mirrored from speech-worker. Default None
    # keeps the legacy g2p-based ``evaluate_pronunciation`` path (which does
    # not produce phoneme-level diagnoses) backward compatible.
    phonemeResults: list[PhonemeResult] | None = None
    notice: ReadingPerformanceNotice | None = None


class DrillPairResponse(BaseModel):
    """Mirror of ``BE/speech-worker/app/core/models.DrillPairResponse``.

    ai-service consumes Kafka payloads produced by speech-worker; the two
    schemas must stay in sync. ``exampleWords`` uses camelCase to match the
    wire contract defined in BE/speech-worker.
    """

    canonical: str
    realized: str
    exampleWords: list[str] = Field(default_factory=list)


class WordFeedbackContext(BaseModel):
    """Input payload for the LLM augmentation entry point (WS3).

    One per word. The LLM is asked to fill any feedback gaps in
    ``ruleFeedback``; ``diagnosis`` provides the per-phoneme classification
    the rule layer already computed (or that we have from
    speech-worker's wordResults).
    """

    original: str
    standardPronunciation: str
    userPronunciation: str  # 한글로 표시된 사용자 발음 (WS2가 채운 recognized_text의 slice)
    isCorrect: bool
    ruleFeedback: list[WordFeedback] = Field(default_factory=list)
    diagnosis: list[PhonemeResult] = Field(default_factory=list)


# ─── TTS (Gemini API native) ─────────────────────────────────────────────────
#
# Server-side TTS path that complements the FE-side Supertonic ONNX engine.
# The FE provider picks the backend by voice id; Gemini ids round-trip to this
# endpoint, Supertonic ids stay client-side. See FE/.../lib/tts/provider.tsx.


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=2000)
    voiceId: str = Field(..., min_length=1, max_length=64)


class TTSAudioResult(BaseModel):
    """Base64-encoded WAV audio synthesized by Gemini API."""

    audioBase64: str
    mime: str = "audio/wav"
    sampleRate: int = 24000
    voiceId: str
