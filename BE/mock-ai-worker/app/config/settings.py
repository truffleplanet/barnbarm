from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../../.env", "../.env", ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_speech_request_topic: str = "speech_request"
    kafka_speech_response_topic: str = "speech_response"
    kafka_llm_request_topic: str = "llm_request"
    kafka_llm_response_topic: str = "llm_response"
    kafka_group_id: str = "mock-ai-worker-group"
    mock_delay_seconds: int = 60


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
