from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../../.env", "../.env", ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    kafka_bootstrap_servers: str = Field(
            default="kafka:9092",
            validation_alias=AliasChoices(
                "KAFKA_BOOTSTRAP_SERVERS",
                "DEV_KAFKA_BOOTSTRAP_SERVERS",
                "LOCAL_KAFKA_BOOTSTRAP_SERVERS"
            )
        )
    kafka_speech_request_topic: str = "speech_request"
    kafka_speech_response_topic: str = "speech_response"
    kafka_conversation_request_topic: str = "conversation_request"
    kafka_conversation_response_topic: str = "conversation_response"
    kafka_group_id: str = "mock-ai-worker-group"
    kafka_auto_offset_reset: str = "earliest"
    mock_delay_seconds: float = 15.0
    # Per-topic kill switches so a real worker (speech-worker or
    # conversation-worker) can take over one topic while mock keeps
    # serving the others. Local compose sets MOCK_SPEECH_ENABLED=false
    # once BE/speech-worker is up, MOCK_CONVERSATION_ENABLED=false once
    # BE/conversation-worker is up.
    mock_speech_enabled: bool = Field(default=True, alias="MOCK_SPEECH_ENABLED")
    mock_conversation_enabled: bool = Field(
        default=True, alias="MOCK_CONVERSATION_ENABLED"
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
