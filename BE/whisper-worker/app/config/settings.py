"""whisper-worker configuration.

Production target is **RunPod Pod + Kafka** — same operating model as
``BE/speech-worker`` and ``BE/conversation-worker``.

Track Q (2026-05-19): transport switched from HTTP+WebSocket to Kafka
(``whisper_request`` → ``whisper_response``). RunPod Pod ID 변경 시마다
``WHISPER_WORKER_URL`` 을 EC2/Jenkins env 에 갱신해야 했던 운영 부담을
제거 — 이제 worker 는 Kafka outbound 만 사용하므로 Pod 의 inbound port
의존이 영구히 사라짐. inference HTTP 엔드포인트는 제거됐고, FastAPI 는
healthcheck (``/actuator/health``) + Prometheus (``/metrics``) 의 probe
용으로만 남아 있음.

모델 선택 (Track K, 2026-05-19):
- 기본 ``WHISPER_MODEL_ID=openai/whisper-large-v3-turbo`` — Jenkins build
  단계에서 이미지에 bake. KO fine-tune 변종 (``ghost613/...``) 도 동일
  weight 셋이라 env override 만으로 교체 가능.
- ``WHISPER_DEVICE=auto``: cuda 가용 시 cuda, 아니면 cpu. ``cuda*`` 명시 +
  CUDA 미가용 시 hard fail (silent CPU fallback 금지 — 트랙 J1 약속).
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

    # ---- Kafka (Track Q — mirrors speech-worker / conversation-worker) ----
    kafka_bootstrap_servers: str = Field(
        default="kafka:9092",
        validation_alias=AliasChoices(
            "KAFKA_BOOTSTRAP_SERVERS",
            "DEV_KAFKA_BOOTSTRAP_SERVERS",
            "LOCAL_KAFKA_BOOTSTRAP_SERVERS",
        ),
    )
    kafka_whisper_request_topic: str = Field(
        default="whisper_request", alias="KAFKA_WHISPER_REQUEST_TOPIC"
    )
    kafka_whisper_response_topic: str = Field(
        default="whisper_response", alias="KAFKA_WHISPER_RESPONSE_TOPIC"
    )
    # whisper-worker stays in its own consumer group so it never shares
    # offsets with speech / conversation workers even when KAFKA_GROUP_ID
    # is set globally in deploy_env_runpod.
    kafka_group_id: str = Field(
        default="whisper-worker-group", alias="KAFKA_GROUP_ID"
    )
    kafka_auto_offset_reset: str = Field(
        default="earliest", alias="KAFKA_AUTO_OFFSET_RESET"
    )

    # ---- Health endpoint (FastAPI /actuator/health for orchestrator probes) ----
    # speech-worker 가 8002, conversation-worker 가 8003 — 8004 로 잡아
    # docker-compose.local 에서 셋이 공존할 수 있게.
    server_port: int = Field(default=8004, alias="HEALTH_PORT")

    # ---- Model selection ----
    # HuggingFace repo id 또는 로컬 디렉토리 경로. 이미지에 bake 한 경우
    # ``/models/whisper`` 같은 로컬 경로 권장 (런타임 HF 다운로드 회피).
    whisper_model_id: str = Field(
        default="openai/whisper-small",
        validation_alias=AliasChoices("WHISPER_MODEL_ID", "WHISPER_MODEL_SIZE"),
    )
    # 기본 한국어. 클라이언트 요청에서 override 가능.
    whisper_language: str = Field(default="ko", alias="WHISPER_LANGUAGE")
    whisper_task: Literal["transcribe", "translate"] = Field(
        default="transcribe", alias="WHISPER_TASK"
    )
    # "cpu" / "cuda" / "cuda:0" / "auto". auto → cuda 가용 시 cuda, 아니면 cpu.
    whisper_device: str = Field(default="auto", alias="WHISPER_DEVICE")
    # fp16 (cuda 기본) / fp32 / bf16. auto → device 에 따라 결정.
    whisper_dtype: Literal["auto", "fp16", "fp32", "bf16"] = Field(
        default="auto", alias="WHISPER_DTYPE"
    )
    # Greedy / beam. beam_size=1 = greedy. 회화 latency 우선이면 1, 정확도 우선 4~5.
    whisper_beam_size: int = Field(default=1, alias="WHISPER_BEAM_SIZE")
    # generate() 의 max_new_tokens. 회화 최대 길이 캡 — 한국어 평균 ~3 chars/sec,
    # 30s 입력 + 마진.
    whisper_max_new_tokens: int = Field(
        default=440, alias="WHISPER_MAX_NEW_TOKENS"
    )
    # HF 토큰. gated repo 다운로드용. 이미지 build-time 에 모델을 bake 했다면 None.
    hf_token: str | None = Field(
        default=None,
        validation_alias=AliasChoices("HF_TOKEN", "HUGGINGFACE_HUB_TOKEN"),
    )

    # ---- Audio preprocessing ----
    # Whisper 표준 sample rate. ai-service 가 이미 16k mono 로 보내므로
    # 일반적으로 resample 불필요. 입력이 다르면 torchaudio.resample 강제.
    target_sample_rate: int = Field(default=16_000, alias="WHISPER_TARGET_SR")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
