# syntax=docker/dockerfile:1.4
# whisper-worker image — Korean conversation STT (transformers + PyTorch CUDA).
# 빌드 context 는 REPO ROOT (Jenkins 가 거기서 호출). speech-worker 와
# 동일 패턴: AI/packages/common (logging_util, schemas) 를 mount 하기 위함.
#
# Track Q (2026-05-19): transport 가 HTTP/WS → Kafka 로 영구 전환.
# 컨테이너의 inbound port 의존이 사라졌고 (Kafka outbound 만 사용),
# 노출되는 8004 는 healthcheck/metrics probe 전용. RunPod Pod 의 port
# expose 도 함께 제거 (Infra/runpod/deploy.py).
#
# Track R (2026-05-19): BuildKit syntax directive (line 1) 활성화로
# `RUN --mount=type=cache,...` 가능. Whisper FP16 체크포인트 (~1.6GB)
# HF download 를 builder cache mount 에 보존 → 같은 WHISPER_MODEL_ID
# 재빌드 시 즉시 hit. registry cache (--cache-from/to) 와 함께 동작.
#
# Base: nvidia/cuda 12.1 cudnn8 runtime, ubuntu 22.04 — PyTorch 2.3+ 의
# CUDA wheel (cu121) 과 호환. Jenkins ec2-agent 는 GPU 없음 — 빌드는 그냥
# `pip install` 만 하므로 CPU 에이전트에서 안전. 런타임 GPU 는 RunPod L4.
FROM nvidia/cuda:12.1.1-cudnn8-runtime-ubuntu22.04

# tzdata 등 일부 패키지가 첫 설치 시 timezone 선택 prompt 를 띄워 docker build 가 hang.
# noninteractive frontend + TZ=Etc/UTC 으로 자동 무인 진행.
ENV DEBIAN_FRONTEND=noninteractive \
    TZ=Etc/UTC

# - python3.11: 워크스페이스 표준 (Hydra constraint).
# - libsndfile1: soundfile 의 native 의존.
# - ffmpeg: torchaudio 의 webm/m4a 디코드 backend (선택적이지만 안전망).
# - build-essential, curl: uv installer + native wheel 빌드.
RUN apt-get update && apt-get install -y --no-install-recommends \
        software-properties-common \
        curl \
        ca-certificates \
        ffmpeg \
        libsndfile1 \
        build-essential \
    && add-apt-repository -y ppa:deadsnakes/ppa \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        python3.11 \
        python3.11-venv \
        python3.11-dev \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/bin/python3.11 /usr/local/bin/python3 \
    && ln -sf /usr/bin/python3.11 /usr/local/bin/python

ADD https://astral.sh/uv/install.sh /uv-installer.sh
RUN sh /uv-installer.sh && rm /uv-installer.sh
ENV PATH="/root/.local/bin/:$PATH"
ENV UV_PYTHON=python3.11

WORKDIR /opt

# AI workspace path-deps 해결: bareun-common 만 필요 (스키마 / logging).
COPY AI/pyproject.toml AI/pyproject.toml
COPY AI/packages/common /opt/AI/packages/common

WORKDIR /opt/BE/whisper-worker
COPY BE/whisper-worker/pyproject.toml ./pyproject.toml
RUN uv venv && uv sync --no-dev
ENV PATH="/opt/BE/whisper-worker/.venv/bin:${PATH}"

# ---- Bake the Whisper checkpoint into the image (선택적) ----
# 런타임 HF 다운로드 (1.5GB) 비용을 첫 요청에서 피하려면 build-time 에
# snapshot 을 받아 둔다. HF_TOKEN 은 build-time ARG — 실행 컨테이너에는
# 들어가지 않음. WHISPER_MODEL_ID 가 public 변종(`openai/whisper-large-v3-turbo`)
# 이면 HF_TOKEN 없이도 가능. gated 변종 사용 시
# Jenkins 가 deploy_env_runpod 의 HF_TOKEN 을 --build-arg 로 전달.
ARG WHISPER_MODEL_ID=openai/whisper-large-v3-turbo
ARG HF_TOKEN=
# BuildKit cache mounts (Track R): HF + uv 캐시가 layer 밖에 살아남아
# 다음 빌드에서 동일 WHISPER_MODEL_ID 면 즉시 hit. 이미지 크기 영향 X.
# sharing=locked 로 동일 builder 의 동시 빌드 충돌 방지.
RUN --mount=type=cache,target=/root/.cache/huggingface,sharing=locked \
    --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    mkdir -p /models/whisper && \
    if [ -n "$HF_TOKEN" ]; then \
        uvx --from huggingface_hub \
            hf download "$WHISPER_MODEL_ID" \
                --local-dir /models/whisper \
                --token "$HF_TOKEN"; \
    else \
        uvx --from huggingface_hub \
            hf download "$WHISPER_MODEL_ID" \
                --local-dir /models/whisper; \
    fi

# ---- Application source ----
COPY BE/whisper-worker/app ./app

# 런타임 default. RunPod env override 가능.
# - WHISPER_MODEL_ID: bake 한 로컬 경로 (HF hit 회피). 다른 모델로 교체하면
#   재빌드. 실 RunPod 에선 ENV 로 path-or-id 토글.
# - WHISPER_DEVICE=auto: cuda 가용 시 자동 사용. cpu Pod 으로 임시 띄울 때도
#   동일 이미지 사용 가능.
# - HEALTH_PORT=8004: healthcheck / metrics 만 노출. speech(8002) /
#   conversation(8003) / whisper(8004) 셋이 docker-compose.local 에서 공존.
#   Track Q 이후 inference 요청은 Kafka 로만 흐르므로 RunPod proxy port
#   expose 는 불필요 (Infra/runpod/deploy.py 가 빈 문자열 ports 로 생성).
ENV WHISPER_MODEL_ID=/models/whisper \
    WHISPER_DEVICE=auto \
    WHISPER_DTYPE=auto \
    WHISPER_LANGUAGE=ko \
    WHISPER_TASK=transcribe \
    WHISPER_BEAM_SIZE=1 \
    HEALTH_PORT=8004

# probe 용 health port. inference 는 Kafka outbound 만 사용.
EXPOSE 8004

CMD ["python", "-m", "app.main"]
