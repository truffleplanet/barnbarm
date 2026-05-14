# conversation-worker image — built from REPO ROOT so AI/packages/ are
# reachable. Jenkins / docker-compose set the build context to the repo
# root and point `dockerfile:` at this file. Mirrors BE/speech-worker/Dockerfile.
#
# Base: official llama.cpp server-cuda image — ships `llama-server` on
# PATH plus CUDA runtime. We add Python 3.11 + uv on top so the same
# container can run the Kafka bridge alongside the llama-server subprocess.
FROM ghcr.io/ggml-org/llama.cpp:server-cuda

# Base image is Ubuntu 24.04 (noble) which ships python3.12 — no
# python3.11 in default repos. Let uv install the pinned 3.11 itself
# (matches the Hydra-era convention shared with the rest of AI/).
# Audio libs aren't needed on this Pod (no waveform processing).
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        ca-certificates \
        build-essential \
    && rm -rf /var/lib/apt/lists/*

ADD https://astral.sh/uv/install.sh /uv-installer.sh
RUN sh /uv-installer.sh && rm /uv-installer.sh
ENV PATH="/root/.local/bin/:$PATH"

RUN uv python install 3.11
ENV UV_PYTHON=3.11

WORKDIR /opt

# Copy the AI workspace first so path-deps resolve. Conversation worker
# needs `bareun-common` (shared schemas) and `bareun-conversation`
# (GemmaTutorClient). The other AI packages (asr/scoring/feedback/g2p)
# belong to speech-worker and stay out of this image.
COPY AI/pyproject.toml AI/pyproject.toml
COPY AI/packages/common /opt/AI/packages/common
COPY AI/packages/conversation /opt/AI/packages/conversation

WORKDIR /opt/BE/conversation-worker
COPY BE/conversation-worker/pyproject.toml ./pyproject.toml
RUN uv venv && uv sync --no-dev
ENV PATH="/opt/BE/conversation-worker/.venv/bin:${PATH}"

# ---- Bake the Gemma GGUF into the image (same pattern as speech-worker) ----
# Gemma is a gated repo on HuggingFace, so the operator's HF account must
# have accepted the Gemma license. HF_TOKEN is a build-time ARG, not
# runtime — the running container has no HF access and no token in env.
# The snapshot lands in /models/gemma; the token does not survive into
# the layer (the cache dir is wiped). For maximum hygiene Jenkins should
# pass HF_TOKEN via `--secret id=hf_token`; the ARG form is the simpler
# equivalent and acceptable for a private registry.
ARG HF_GEMMA_REPO_ID=google/gemma-4-E4B
ARG HF_GEMMA_FILE=gemma-4-e4b.gguf
ARG HF_REVISION=main
ARG HF_TOKEN
RUN test -n "$HF_TOKEN" \
    && mkdir -p /models/gemma \
    && uv run --with "huggingface_hub[cli]" -- \
        huggingface-cli download "$HF_GEMMA_REPO_ID" "$HF_GEMMA_FILE" \
            --revision "$HF_REVISION" \
            --local-dir /models/gemma \
            --token "$HF_TOKEN" \
    && ln -sf "/models/gemma/$HF_GEMMA_FILE" /models/gemma/model.gguf \
    && rm -rf /root/.cache/huggingface /root/.cache/uv

# ---- Application source ----
COPY BE/conversation-worker/app ./app

# Defaults match the bake location above. Runtime env can override
# (e.g. if we later switch to a Network Volume mount).
ENV GEMMA_MODEL_PATH=/models/gemma/model.gguf \
    LLAMA_SERVER_HOST=127.0.0.1 \
    LLAMA_SERVER_PORT=8000 \
    LLAMA_MODEL_ALIAS=gemma-4-e4b-gguf \
    LLAMA_N_GPU_LAYERS=-1 \
    LLAMA_CTX_SIZE=4096 \
    HEALTH_PORT=8003

EXPOSE 8003

CMD ["python", "-m", "app.main"]
