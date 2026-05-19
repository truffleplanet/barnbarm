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

    # Whisper STT — track K (2026-05-19): 별도 RunPod GPU Pod (BE/whisper-worker).
    # WHISPER_WORKER_URL 미설정이면 ai-service 가 부팅 시점에 RuntimeError 로
    # hard fail — silent local fallback 으로 latency 가 가려지는 것 차단.
    # WHISPER_WORKER_WS_URL 미설정 시 HTTP URL 의 scheme 만 ws/wss 로 바꿔 사용.
    whisper_worker_url: str | None = Field(
        default=None, validation_alias="WHISPER_WORKER_URL"
    )
    whisper_worker_ws_url: str | None = Field(
        default=None, validation_alias="WHISPER_WORKER_WS_URL"
    )
    # Worker 호출 timeout (단일 utterance 기준). large-v3-turbo + L4 fp16 RTF
    # ~0.05 면 30s audio → ~1.5s 추론, 네트워크 마진 포함 15s 면 충분.
    whisper_worker_timeout_s: float = Field(
        default=30.0, validation_alias="WHISPER_WORKER_TIMEOUT_S"
    )
    # 일시적 5xx / 네트워크 장애 재시도. 2 회면 한 번의 RunPod proxy 깜빡임은
    # 흡수, 영구 장애에선 빠르게 포기.
    whisper_worker_retries: int = Field(
        default=2, validation_alias="WHISPER_WORKER_RETRIES"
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
