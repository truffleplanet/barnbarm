from functools import lru_cache
from typing import Literal

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.kafka.topics import KafkaTopics

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../../.env", "../.env", ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    environment: Literal["local", "dev"] = "local"
    debug: bool = False
    log_level: str = "INFO"

    app_name: str = "ai-service"
    app_description: str = "AI service backend built with FastAPI"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"

    docs_url: str | None = "/docs"
    redoc_url: str | None = "/redoc"
    openapi_url: str | None = "/openapi.json"

    allowed_origins: list[str] = ["*"]


    # Redis
    local_redis_host: str = Field(default="localhost", validation_alias="LOCAL_REDIS_HOST")
    local_redis_port: int = Field(default=6379, validation_alias="LOCAL_REDIS_PORT")
    local_redis_password: str | None = Field(default=None, validation_alias="LOCAL_REDIS_PASSWORD")
    redis_ttl_seconds: int = Field(default=3600, validation_alias="REDIS_TTL_SECONDS")

    dev_redis_host: str = Field(default="localhost", validation_alias="DEV_REDIS_HOST")
    dev_redis_port: int = Field(default=6379, validation_alias="DEV_REDIS_PORT")
    dev_redis_password: str | None = Field(default=None, validation_alias="DEV_REDIS_PASSWORD")

    # Gemini
    google_api_key: str | None = Field(default=None, validation_alias="GOOGLE_API_KEY")

    # Whisper STT — Track Q (2026-05-19): HTTP/WS → **Kafka** transport 영구
    # 전환. ``WHISPER_WORKER_URL`` / ``WHISPER_WORKER_RETRIES`` 는 더 이상
    # 사용되지 않음 (제거됨). timeout 만 유지 — Kafka publish + 추론 + response
    # consume 까지의 단일 utterance 응답 ceiling.
    #
    # Track K (2026-05-19) 시절의 ``WHISPER_WORKER_URL`` env 는 마이그레이션
    # 완료 후 deploy_env_runpod / Infra/main_api/.env 에서 제거할 것
    # (AI/docs/whisper-kafka-transport-2026-05-19.md 참고).
    whisper_worker_timeout_s: float = Field(
        default=30.0, validation_alias="WHISPER_WORKER_TIMEOUT_S"
    )
    whisper_language: str = Field(default="ko", validation_alias="WHISPER_LANGUAGE")
    whisper_beam_size: int = Field(
        default=1, validation_alias="WHISPER_BEAM_SIZE"
    )

    # Kafka
    local_kafka_bootstrap_servers: str = Field(default="kafka:9092", validation_alias="LOCAL_KAFKA_BOOTSTRAP_SERVERS")
    dev_kafka_bootstrap_servers: str = Field(default="kafka:9092", validation_alias="DEV_KAFKA_BOOTSTRAP_SERVERS")

    kafka_topics: KafkaTopics = KafkaTopics()

    @computed_field
    @property
    def kafka_bootstrap_servers(self) -> str:
        return self.dev_kafka_bootstrap_servers if self.environment == "dev" else self.local_kafka_bootstrap_servers

    @computed_field
    @property
    def redis_host(self) -> str:
        return self.dev_redis_host if self.environment == "dev" else self.local_redis_host

    @computed_field
    @property
    def redis_port(self) -> int:
        return self.dev_redis_port if self.environment == "dev" else self.local_redis_port

    @computed_field
    @property
    def redis_password(self) -> str | None:
        return self.dev_redis_password if self.environment == "dev" else self.local_redis_password

    @computed_field
    @property
    def redis_url(self) -> str:
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/0"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
