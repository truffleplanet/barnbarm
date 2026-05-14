# speech-worker image — built from REPO ROOT so AI/packages/ are reachable.
# Jenkins / docker-compose set the build context to the repo root and
# point `dockerfile:` at this file.
FROM python:3.11-slim

# torchaudio + soundfile need libsndfile; build-essential for any native
# wheels (jiwer / scoring deps may compile during sync).
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        libsndfile1 \
        build-essential \
    && rm -rf /var/lib/apt/lists/*

ADD https://astral.sh/uv/install.sh /uv-installer.sh
RUN sh /uv-installer.sh && rm /uv-installer.sh
ENV PATH="/root/.local/bin/:$PATH"

WORKDIR /opt

# Copy the AI workspace first so path-deps resolve. Data/outputs trees
# are not copied — model weights come from HuggingFace Hub below, raw
# datasets are training-only.
COPY AI/pyproject.toml AI/pyproject.toml
COPY AI/packages/common /opt/AI/packages/common
COPY AI/packages/g2p /opt/AI/packages/g2p
COPY AI/packages/asr /opt/AI/packages/asr
COPY AI/packages/scoring /opt/AI/packages/scoring
COPY AI/packages/feedback /opt/AI/packages/feedback

WORKDIR /opt/BE/speech-worker
COPY BE/speech-worker/pyproject.toml ./pyproject.toml
RUN uv venv && uv sync --no-dev
ENV PATH="/opt/BE/speech-worker/.venv/bin:${PATH}"

# ---- Pattern A: bake the model checkpoint into the image ----
# HF_TOKEN is a build-time ARG, not runtime — the running container has
# no HF access and no token in its env. The snapshot is materialized into
# /models/asr and only the resulting files (not the token) end up in the
# image layer. For maximum hygiene Jenkins should pass HF_TOKEN via
# `--secret id=hf_token`; the ARG form is the simpler equivalent and
# acceptable for a private-registry image.
ARG HF_REPO_ID=seunghun9927/bareun-wav2vec2-korean-phoneme
ARG HF_REVISION=main
ARG HF_TOKEN
RUN test -n "$HF_TOKEN" && \
    huggingface-cli download "$HF_REPO_ID" \
        --revision "$HF_REVISION" \
        --local-dir /models/asr \
        --token "$HF_TOKEN" \
    && rm -rf /root/.cache/huggingface

# ---- Application source ----
COPY BE/speech-worker/app ./app

# Defaults match Pattern A's bake location. Runtime env can still
# override (e.g. if we later switch to a Network Volume mount).
ENV MODEL_CHECKPOINT_DIR=/models/asr \
    MODEL_VOCAB_PATH=/models/asr/vocab.json \
    MODEL_DEVICE=auto \
    AI_WORKER_TRANSPORT=kafka

EXPOSE 8002

CMD ["python", "-m", "app.main"]
