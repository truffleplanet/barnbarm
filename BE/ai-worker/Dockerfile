# ai-worker image. Built from REPO ROOT because the bareun_* packages
# live in AI/packages/ — outside this directory. Compose sets the build
# context to `..` and passes this file via `dockerfile:`.
FROM python:3.11-slim

# torchaudio + soundfile need libsndfile at runtime; build tools sometimes
# needed for native wheels (jiwer in scoring, etc.).
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        libsndfile1 \
        build-essential \
    && rm -rf /var/lib/apt/lists/*

ADD https://astral.sh/uv/install.sh /uv-installer.sh
RUN sh /uv-installer.sh && rm /uv-installer.sh
ENV PATH="/root/.local/bin/:$PATH"

WORKDIR /opt

# Copy the AI workspace first so path-deps resolve. We don't need the
# data/outputs trees — those are mounted at runtime. Tests/scripts are
# also skipped to keep the image lean.
COPY AI/pyproject.toml AI/pyproject.toml
COPY AI/packages/common /opt/AI/packages/common
COPY AI/packages/g2p /opt/AI/packages/g2p
COPY AI/packages/asr /opt/AI/packages/asr
COPY AI/packages/scoring /opt/AI/packages/scoring
COPY AI/packages/feedback /opt/AI/packages/feedback

WORKDIR /opt/BE/ai-worker
COPY BE/ai-worker/pyproject.toml ./pyproject.toml
RUN uv venv && uv sync --no-dev

COPY BE/ai-worker/app ./app

ENV PATH="/opt/BE/ai-worker/.venv/bin:${PATH}"

EXPOSE 8002

CMD ["python", "-m", "app.main"]
