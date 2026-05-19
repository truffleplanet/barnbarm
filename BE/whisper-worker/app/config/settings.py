"""whisper-worker configuration.

Production target is **RunPod Pod + HTTP(WS)**. Unlike speech-worker
(Kafka-only) and conversation-worker (vLLM subprocess), this Pod exposes
a synchronous HTTP+WebSocket transcribe API on a public RunPod proxy
port. ai-service is the only client.

모델 선택 (Track K, 2026-05-19):
- 기본 ``WHISPER_MODEL_ID=seastar105/whisper-small-ko-zeroth`` —
  검증된 KO fine-tune small (CPU smoke 가능). 운영 권장:
  ``ghost613/whisper-large-v3-turbo-korean`` (faster-whisper variant 가
  유명하지만 transformers 변종도 동일 weight 공유. 1.5GB fp16).
- ``ghost613/...`` 는 RunPod L4 24GB 에 충분히 적재됨. base whisper
  변종(``openai/whisper-large-v3``)도 ``WHISPER_MODEL_ID`` 만 바꾸면
  교체 가능.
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

    # ---- HTTP/WS server ----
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
    # HF 토큰. gated repo (예: openai 변종은 public 이지만 KO fine-tune 중
    # 일부는 gated) 다운로드용. 이미지 build-time 에 모델을 bake 했다면 None.
    hf_token: str | None = Field(
        default=None,
        validation_alias=AliasChoices("HF_TOKEN", "HUGGINGFACE_HUB_TOKEN"),
    )

    # ---- WS streaming ----
    # WebSocket 으로 audio chunk 를 받을 때 한 utterance 의 최대 길이.
    # 30s = whisper 의 한 segment 길이 cap. 클라이언트가 그 이상 보내면
    # 강제 종료 + 부분 결과 반환.
    ws_max_audio_seconds: float = Field(
        default=30.0, alias="WHISPER_WS_MAX_AUDIO_SECONDS"
    )
    # WS handshake 후 첫 audio chunk 가 도착하기까지 기다리는 시간.
    ws_first_chunk_timeout_s: float = Field(
        default=10.0, alias="WHISPER_WS_FIRST_CHUNK_TIMEOUT_S"
    )

    # ---- Audio preprocessing ----
    # Whisper 표준 sample rate. ai-service 가 이미 16k mono 로 보내므로
    # 일반적으로 resample 불필요. 입력이 다르면 torchaudio.resample 강제.
    target_sample_rate: int = Field(default=16_000, alias="WHISPER_TARGET_SR")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
