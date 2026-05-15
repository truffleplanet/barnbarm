from pydantic import BaseModel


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


class PhonemeResult(BaseModel):
    """Mirror of ``BE/speech-worker/app/core/models.PhonemeResult``.

    ai-service consumes Kafka payloads produced by speech-worker; the two
    schemas must stay byte-identical so the JSON round-trips without any
    custom adapter. WS0 freezes the shape; WS4 wires the field through
    Redis/JPA so it reaches FE intact.
    """

    canonical: str
    realized: str | None = None
    isCorrect: bool
    syllableIndex: int
    errorForm: str | None = None
    l1Signature: str | None = None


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
