"""speech-worker configuration.

Production target is **RunPod Pod + Kafka**. Only Kafka transport is
shipped; the model loads once at startup and a single consumer drives
the pipeline. Earlier branches carried http/serverless transports — they
were removed when Pod-only was confirmed.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../../.env", "../.env", ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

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
    # speech-worker stays in its own consumer group so it won't conflict
    # with mock-ai-worker when both are running (mock should opt out of
    # speech via MOCK_SPEECH_ENABLED=false).
    kafka_group_id: str = Field(default="speech-worker-group", alias="KAFKA_GROUP_ID")
    kafka_auto_offset_reset: str = Field(
        default="earliest", alias="KAFKA_AUTO_OFFSET_RESET"
    )

    # ---- Health endpoint (FastAPI /actuator/health for orchestrator probes) ----
    health_port: int = Field(default=8002, alias="HEALTH_PORT")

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
    # Feedback surface policy. WS1 promoted the default from "l1_only" to
    # "l1_plus_process" so phonological-rule diagnoses surface even when no
    # L1 signature fires (the L1 matcher's coverage was 14% on the audit
    # set; without process-level surfacing the user saw nothing for ~86%
    # of mismatched utterances).
    surface_policy: Literal["l1_only", "l1_plus_process", "all"] = Field(
        default="l1_plus_process", alias="SURFACE_POLICY"
    )
    # Learner L1 fallback when the request doesn't supply one. None disables
    # L1 attach (process/generic still surface under l1_plus_process/all).
    default_l1: str | None = Field(default=None, alias="DEFAULT_L1")

    # ---- Diagnosis calibration knobs (WS1) ----
    # Both env-overridable so WS6 can sweep without redeploying. The
    # pipeline reads these and (when non-None) forwards them to
    # ``bareun_scoring.diagnose_utterance`` as explicit kwargs. ``None``
    # means "use the bareun_scoring default" — and that default itself
    # respects the ``BAREUN_*`` environment variables read inside
    # AI/packages/scoring/.../diagnosis.py, so a single env setting
    # works whether the consumer reads ``settings`` or imports the
    # constants directly.
    min_posterior: float | None = Field(
        default=None,
        validation_alias=AliasChoices("MIN_POSTERIOR", "BAREUN_MIN_POSTERIOR"),
    )
    max_error_rate: float | None = Field(
        default=None,
        validation_alias=AliasChoices("MAX_ERROR_RATE", "BAREUN_MAX_ERROR_RATE"),
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
