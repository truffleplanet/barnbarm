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
