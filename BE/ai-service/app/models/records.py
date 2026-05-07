from pydantic import BaseModel


class CreateRecordResult(BaseModel):
    jobId: str


class PronunciationFeedback(BaseModel):
    type: str
    content: str


class PronunciationEvaluation(BaseModel):
    isCorrect: bool
    standardPronunciation: str
    userPronunciation: str
    feedback: list[PronunciationFeedback]


class RecordStatusResult(BaseModel):
    status: str


class PronunciationRecordResult(BaseModel):
    original: str
    standardPronunciation: str
    userPronunciation: str
    isCorrect: bool
    type: str
    content: str
