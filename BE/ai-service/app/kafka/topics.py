from pydantic import BaseModel


class KafkaTopics(BaseModel):
    speech_request: str = "speech_request"
    speech_response: str = "speech_response"
    conversation_request: str = "conversation_request"
    conversation_response: str = "conversation_response"