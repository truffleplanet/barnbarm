from pydantic import BaseModel


class KafkaTopics(BaseModel):
    speech_request: str = "speech_request"
    speech_response: str = "speech_response"
    conversation_request: str = "conversation_request"
    conversation_response: str = "conversation_response"
    # Track Q (2026-05-19): whisper-worker 가 Kafka 로 전환되면서 추가.
    # speech_* / conversation_* 와 동일 wire pattern (base64 audio inline).
    whisper_request: str = "whisper_request"
    whisper_response: str = "whisper_response"