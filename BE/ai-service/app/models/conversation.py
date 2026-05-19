from pydantic import BaseModel, Field


class ConversationAnalyzeResult(BaseModel):
    jobId: str


class NextQuestionRequest(BaseModel):
    sessionId: int
    nextQuestion: str


class NextQuestionResult(BaseModel):
    sessionId: int
    question: str


class ConversationDrillItem(BaseModel):
    """One minimal-pair drill recommendation from the conversation response.

    Mirrors ``BE/speech-worker/app/models.DrillPairResponse`` with the same
    camelCase wire names so ai-service passes conversation drills through to
    FE using an identical shape to speech drills.

    Populated by conversation-worker (empty list by default since the tutor
    pipeline does not run bareun_feedback scoring). Future integration may
    forward speech-worker drill pairs here once available.
    """

    canonical: str
    realized: str
    exampleWords: list[str] = Field(default_factory=list)
