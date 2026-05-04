from pydantic import BaseModel


class ConversationSessionResult(BaseModel):
    sessionId: int
    question: str


class ConversationAnalyzeResult(BaseModel):
    jobId: str


class NextQuestionRequest(BaseModel):
    sessionId: int
    nextQuestion: str


class NextQuestionResult(BaseModel):
    sessionId: int
    question: str
