# syntax=docker/dockerfile:1.4
# conversation-worker image — built from REPO ROOT so AI/packages/ are
# reachable. Jenkins / docker-compose set the build context to the repo
# root and point `dockerfile:` at this file. Mirrors BE/speech-worker/Dockerfile.
#
# Base: official vLLM OpenAI server image — ships `vllm`, CUDA 12.9 runtime,
# and Python on PATH. We add `uv` on top so the same container can run the
# Kafka bridge alongside the vllm subprocess.
#
# Pinned to a known-good stable cut (May 2026) instead of `:latest` for
# reproducible builds. Bump deliberately when validating a newer release.
#
# BuildKit syntax directive (line 1) enables `RUN --mount=type=cache,...`,
# so the ~8GB Gemma safetensors download below survives between ec2-agent
# builds. Combined with registry cache (Jenkinsfile `--cache-from/to`),
# this avoids the multi-minute HF pull on every CD run.
FROM vllm/vllm-openai:v0.20.2-cu129-ubuntu2404

# vllm image's ENTRYPOINT runs the OpenAI server directly. We need our own
# Python app to be the main process (it forks vllm as a subprocess), so
# clear the entrypoint.
ENTRYPOINT []

# Base image is Ubuntu 24.04 (noble); audio libs aren't needed on this
# Pod (no waveform processing). Let uv install the pinned 3.11 itself
# (matches the Hydra-era convention shared with the rest of AI/).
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

# ---- Bake the Gemma safetensors snapshot into the image ----
# Gemma is a gated repo on HuggingFace, so the operator's HF account must
# have accepted the Gemma 4 license. HF_TOKEN is a build-time ARG, not
# runtime — the running container has no HF access and no token in env.
# The snapshot lands in /models/gemma; the token does not survive into
# the layer (the cache dir is wiped). For maximum hygiene Jenkins should
# pass HF_TOKEN via `--secret id=hf_token`; the ARG form is the simpler
# equivalent and acceptable for a private registry.
#
# vLLM loads from a *directory* (not a single file), so we snapshot the
# full repo — safetensors shards + tokenizer + config.
#
# **반드시 instruct (-it) 변종** 을 사용. base 모델 (`google/gemma-4-E4B`)은
# tokenizer/모델 metadata 에 chat_template 이 없어서 transformers v4.44+
# 의 vLLM OpenAI chat completions 가 "default chat template is no longer
# allowed" 400 으로 모든 요청을 거절한다. `app.core.vllm_server.start()`
# 가 부팅 시점에 `tokenizer_config.json` 의 chat_template 존재 여부를
# 확인하므로 잘못된 변종으로 빌드되면 Pod 가 곧장 실패한다.
ARG HF_GEMMA_REPO_ID=google/gemma-4-E4B-it
ARG HF_REVISION=main
ARG HF_TOKEN
# BuildKit cache mounts: `/root/.cache/huggingface` carries the HF download
# between builds; `/root/.cache/uv` keeps the `uvx` resolver/download cache.
# Both live outside the final image layer — no size impact, just speed.
# `sharing=locked` serialises concurrent builds against the same cache dir.
RUN --mount=type=cache,target=/root/.cache/huggingface,sharing=locked \
    --mount=type=cache,target=/root/.cache/uv,sharing=locked \
    test -n "$HF_TOKEN" \
    && mkdir -p /models/gemma \
    && uvx --from huggingface_hub \
        hf download "$HF_GEMMA_REPO_ID" \
            --revision "$HF_REVISION" \
            --local-dir /models/gemma \
            --token "$HF_TOKEN" \
    && python3 -c "import json, os, sys; \
d = '/models/gemma'; \
cfg_path = os.path.join(d, 'tokenizer_config.json'); \
jinja_path = os.path.join(d, 'chat_template.jinja'); \
proc_path = os.path.join(d, 'processor_config.json'); \
cfg = json.load(open(cfg_path)) if os.path.isfile(cfg_path) else {}; \
have_field = bool(cfg.get('chat_template')); \
have_jinja = os.path.isfile(jinja_path); \
proc = json.load(open(proc_path)) if os.path.isfile(proc_path) else {}; \
have_proc = bool(proc.get('chat_template')); \
sys.stderr.write(f'[gemma snapshot] chat_template sources: tokenizer_config={have_field} jinja={have_jinja} processor={have_proc}\n'); \
sys.exit(0 if (have_field or have_jinja or have_proc) else 1)" \
    || { echo \
        '[FATAL] Gemma snapshot at /models/gemma has no chat_template in any of' \
        'tokenizer_config.json, chat_template.jinja, processor_config.json.' \
        'Rebuild with an instruct variant (e.g. google/gemma-4-E4B-it).' \
        'See AI/docs/conversation-chat-template-hotfix-2026-05-19.md.' \
        >&2; exit 1; }

# ---- Application source ----
COPY BE/conversation-worker/app ./app

# Defaults match the bake location above. Runtime env can override
# (e.g. if we later switch to a Network Volume mount).
ENV GEMMA_MODEL_DIR=/models/gemma \
    VLLM_SERVER_HOST=127.0.0.1 \
    VLLM_SERVER_PORT=8000 \
    VLLM_SERVED_MODEL_NAME=gemma-4-e4b \
    VLLM_MAX_MODEL_LEN=8192 \
    VLLM_DTYPE=bfloat16 \
    VLLM_GPU_MEMORY_UTILIZATION=0.90 \
    HEALTH_PORT=8003

EXPOSE 8003

CMD ["python", "-m", "app.main"]
