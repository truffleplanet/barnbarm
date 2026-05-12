"""ai-worker configuration.

Settings split into two groups:

* **Transport-agnostic** — model paths, surface policy, default learner L1.
  Used by the core pipeline regardless of how requests arrive.
* **Transport-specific** — Kafka topics/bootstrap, HTTP port. Read only by
  the transport layer that owns the corresponding integration.

The transport that's actually run is selected by ``AI_WORKER_TRANSPORT``
(``kafka`` | ``http``). Defaults to ``kafka`` to mirror mock-ai-worker.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


TransportName = Literal["kafka", "http"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../../.env", "../.env", ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    # ---- Transport selection ----
    transport: TransportName = Field(default="kafka", alias="AI_WORKER_TRANSPORT")

    # ---- Kafka (mirrors mock-ai-worker) ----
    kafka_bootstrap_servers: str = Field(
        default="kafka:9092",
        validation_alias=AliasChoices(
            "KAFKA_BOOTSTRAP_SERVERS",
            "DEV_KAFKA_BOOTSTRAP_SERVERS",
            "LOCAL_KAFKA_BOOTSTRAP_SERVERS",
        ),
    )
    kafka_speech_request_topic: str = Field(
        default="speech_request", alias="KAFKA_SPEECH_REQUEST_TOPIC"
    )
    kafka_speech_response_topic: str = Field(
        default="speech_response", alias="KAFKA_SPEECH_RESPONSE_TOPIC"
    )
    # ai-worker stays in its own consumer group so it won't conflict with
    # mock-ai-worker when both are running (mock should opt out of speech
    # via MOCK_SPEECH_ENABLED=false).
    kafka_group_id: str = Field(default="ai-worker-group", alias="KAFKA_GROUP_ID")
    kafka_auto_offset_reset: str = Field(
        default="earliest", alias="KAFKA_AUTO_OFFSET_RESET"
    )

    # ---- HTTP transport (placeholder for future Serverless path) ----
    http_host: str = "0.0.0.0"
    http_port: int = 8002

    # ---- Model paths (mounted by deployer) ----
    # Local default mirrors the repo layout; Docker overrides via env.
    model_checkpoint_dir: str = Field(
        default="../../AI/outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075",
        alias="MODEL_CHECKPOINT_DIR",
    )
    model_vocab_path: str = Field(
        default="../../AI/data/dataset_build/artifacts/combined/vocab.json",
        alias="MODEL_VOCAB_PATH",
    )
    # "cpu" or "cuda" or "cuda:0". Auto-detect when "auto".
    model_device: str = Field(default="auto", alias="MODEL_DEVICE")

    # ---- Pipeline defaults ----
    # Feedback surface policy. l1_only is the FP-defense default validated
    # in scoring-coverage-matrix.md §8.1.
    surface_policy: Literal["l1_only", "l1_plus_process", "all"] = Field(
        default="l1_only", alias="SURFACE_POLICY"
    )
    # Learner L1 fallback when the request doesn't supply one. None disables
    # L1 attach (process/generic still surface under l1_plus_process/all).
    default_l1: str | None = Field(default=None, alias="DEFAULT_L1")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
