"""conversation-worker configuration.

Production target is **RunPod Pod + Kafka** — same operating model as
``BE/speech-worker``. Only difference: this worker hosts a llama.cpp HTTP
server (Gemma 4 E4B GGUF) as a subprocess, and bridges
``conversation_request`` ↔ ``conversation_response``.
"""

from __future__ import annotations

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

    # ---- Kafka (mirrors speech-worker) ----
    kafka_bootstrap_servers: str = Field(
        default="kafka:9092",
        validation_alias=AliasChoices(
            "KAFKA_BOOTSTRAP_SERVERS",
            "DEV_KAFKA_BOOTSTRAP_SERVERS",
            "LOCAL_KAFKA_BOOTSTRAP_SERVERS",
        ),
    )
    kafka_conversation_request_topic: str = Field(
        default="conversation_request",
        alias="KAFKA_CONVERSATION_REQUEST_TOPIC",
    )
    kafka_conversation_response_topic: str = Field(
        default="conversation_response",
        alias="KAFKA_CONVERSATION_RESPONSE_TOPIC",
    )
    # Stays in its own group so speech-worker (speech) and conversation-worker
    # never share offsets. mock-speech-worker should opt out via its own flag.
    kafka_group_id: str = Field(
        default="conversation-worker-group", alias="KAFKA_GROUP_ID"
    )
    kafka_auto_offset_reset: str = Field(
        default="earliest", alias="KAFKA_AUTO_OFFSET_RESET"
    )

    # ---- Health endpoint (FastAPI for orchestrator probes) ----
    # speech-worker uses 8002; keep 8003 so both can coexist in
    # docker-compose.local without a port collision.
    health_port: int = Field(default=8003, alias="HEALTH_PORT")

    # ---- llama.cpp server (subprocess inside this container) ----
    llama_server_host: str = Field(default="127.0.0.1", alias="LLAMA_SERVER_HOST")
    llama_server_port: int = Field(default=8000, alias="LLAMA_SERVER_PORT")
    # Bound by the OpenAI client at runtime; the model NAME the client
    # sends matches what llama-server registers via --alias.
    llama_model_alias: str = Field(default="gemma-4-e4b-gguf", alias="LLAMA_MODEL_ALIAS")
    # Path inside the container — Dockerfile bakes the GGUF here.
    gemma_model_path: str = Field(
        default="/models/gemma/model.gguf", alias="GEMMA_MODEL_PATH"
    )
    # -1 = offload all layers. Override for partial-CPU debug.
    llama_n_gpu_layers: int = Field(default=-1, alias="LLAMA_N_GPU_LAYERS")
    llama_ctx_size: int = Field(default=4096, alias="LLAMA_CTX_SIZE")
    llama_parallel: int = Field(default=1, alias="LLAMA_PARALLEL")
    # Readiness gate before Kafka consumer starts.
    llama_startup_timeout_s: int = Field(default=120, alias="LLAMA_STARTUP_TIMEOUT_S")

    # ---- Tutor generation knobs ----
    tutor_temperature: float = Field(default=0.7, alias="TUTOR_TEMPERATURE")
    tutor_max_tokens: int = Field(default=512, alias="TUTOR_MAX_TOKENS")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
