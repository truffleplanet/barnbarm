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


class WordPronunciationResult(BaseModel):
    original: str
    standardPronunciation: str
    userPronunciation: str
    isCorrect: bool
    feedback: list[WordFeedback]
