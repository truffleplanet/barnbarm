# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**바른발음 (Bareun Baleum)** — Korean pronunciation AI coach with phoneme-level analysis, L1-based personalized feedback, and gamification. Monorepo with four top-level modules: `FE/`, `BE/`, `AI/`, `Infra/`.

## Commands

### Repo root (one-time)
```bash
pip install pre-commit && pre-commit install   # installs the L1 label-sync gate (see below)
```

### Frontend (`FE/bareunbaleum/`)
```bash
npm install
npm run dev       # development server
npm run build     # production build
npm run lint      # ESLint
```

### Backend (`BE/`)
```bash
# Start local infra: Kafka, PostgreSQL 16, Redis 7.4.1, core-service, api-gateway,
# ai-service, mock-ai-worker, speech-worker
docker-compose -f BE/docker-compose.local.yaml up

# Run a single JVM service against local infra
cd BE/core-service && ./gradlew bootRun       # port 8081
cd BE/api-gateway  && ./gradlew bootRun       # port 8080
```

### AI (`AI/`)
```bash
make setup                                   # uv sync + pre-commit install
make fmt                                     # ruff format
make lint                                    # ruff check --fix
make test                                    # pytest (run a single test: uv run pytest path/to/test_x.py::test_y)
make train MODULE=asr ARGS="model=wav2vec2_xlsr"  # Hydra-based training
```
**Python version must be 3.11** (Hydra compatibility constraint). Training jobs assume V100-32GB with `CUDA_VISIBLE_DEVICES=3` pinned (Makefile targets default to it).

## Architecture

### Service Topology
```
Browser → API Gateway (8080) → Core Service (8081) ←→ PostgreSQL / Redis
                                     ↓ HTTP
                              AI Service (FastAPI, EC2)
                                     ↕ Kafka (GCP broker in prod / local container in dev)
              ┌──────────────────────┼──────────────────────┐
       speech-worker          whisper-worker         conversation-worker
       (RunPod GPU Pod,       (RunPod GPU Pod,       (RunPod GPU Pod,
        wav2vec2 phoneme       Whisper conversation   Gemma-based LLM
        ASR + scoring)         STT)                   responses)
                              ↑ mock-ai-worker fills in for any worker
                                still under MOCK_*_ENABLED in local dev
```
Kafka is the production transport for all worker traffic (per Track Q, 2026-05-19): payloads are inline base64 audio carried on `<worker>_request` / `<worker>_response` topics. Payload schemas live in `AI/packages/common/src/bareun_common/schemas.py`.

### BE Microservices
- **api-gateway** — Spring Cloud Gateway; routing and security
- **core-service** — Spring Boot 3.5 / Kotlin 1.9 (JVM 21); business logic. Domains: `auth`, `user`, `pronunciation`, `speech`, `game`, `conversation`, `common`
- **ai-service** — FastAPI on EC2; orchestrates Kafka round-trips to GPU workers. Imports schemas from `AI/packages/common`
- **speech-worker** — Kafka consumer on RunPod Pod; phoneme ASR + GOP scoring + L1 diagnosis. Model baked into image from HF private repo `seunghun9927/bareun-wav2vec2-korean-phoneme`. See [BE/speech-worker/DEPLOY.md](BE/speech-worker/DEPLOY.md)
- **whisper-worker** — Kafka consumer on RunPod Pod; conversation STT (`whisper-large-v3-turbo`, GPU-only, no silent CPU fallback). See [BE/whisper-worker/DEPLOY.md](BE/whisper-worker/DEPLOY.md)
- **conversation-worker** — Kafka consumer on RunPod Pod; LLM-driven conversation responses + L1-aware weakness tracking. See [BE/conversation-worker/DEPLOY.md](BE/conversation-worker/DEPLOY.md)
- **mock-ai-worker** — FastAPI + Kafka stub; toggled per-worker via `MOCK_SPEECH_ENABLED` / `MOCK_CONVERSATION_ENABLED` env vars so partial worker rollouts still serve traffic locally

Spring profiles: `application-local.yaml` for local dev (set via `SPRING_PROFILES_ACTIVE=local`).

### AI Python Monorepo (`AI/packages/`)
Managed with `uv` workspace. Seven packages, listed in dependency order:

| Package | Role |
|---|---|
| `bareun-common` | Shared Pydantic schemas, audio utilities, module registry, **L1 taxonomy (source of truth)** |
| `bareun-g2p` | Grapheme-to-phoneme (Korean characters → jamo) |
| `bareun-tts` | Reference audio synthesis |
| `bareun-asr` | Speech recognition — Korean phoneme (K-SAMPA) via wav2vec2; Whisper for word-level |
| `bareun-scoring` | Pronunciation scoring (GOP / wav2vec2) |
| `bareun-feedback` | L1-based feedback generation (rule-based + LLM) |
| `bareun-conversation` | Conversation-mode logic (LLM prompting, weakness tracking) — consumed by `BE/conversation-worker` |

Config management uses **Hydra** (`configs/`); experiment tracking uses **W&B**. Entry point: `scripts/train.py module=<MODULE>`. Hydra group dirs under `configs/`: `module`, `model`, `dataset`, `experiment`, `preprocessing`, `trainer`, `backend`.

### Data Contract
`AI/packages/common/src/bareun_common/schemas.py` is the single source of truth for inter-service data types (`G2PResult`, `ASRResult`, `ScoringResult`, `FeedbackMessage`, `SpeechRequest/Response`, `WhisperRequest/Response`, …). BE's ai-service and every Kafka worker must import from this module — never duplicate these schemas.

### L1 Label Sync Invariant (pre-commit enforced)
`L1Signature` (the per-L1 error-pattern enum) is mirrored across **6 files** spanning AI Python, BE Python workers, and BE Kotlin. The pre-commit hook `l1-label-sync` blocks any commit that desyncs them. Source of truth is `AI/packages/common/src/bareun_common/taxonomy.py`; when you change it, also update:
- `AI/packages/feedback/src/bareun_feedback/l1_signatures.py`
- `AI/packages/feedback/src/bareun_feedback/templates.py`
- `BE/speech-worker/app/adapters/labels.py`
- `BE/conversation-worker/app/core/weaknesses.py`
- `BE/core-service/src/main/kotlin/com/barnbarm/coreservice/domain/user/util/L1SignatureLabels.kt`

Procedure and rationale: [AI/docs/policies/l1-label-sync-policy.md](AI/docs/policies/l1-label-sync-policy.md). Do not skip the hook with `--no-verify`.

### ASR Dataset
Korean phoneme training data lives in `AI/data/` (gitignored). Combined manifests, vocab (39 entries, K-SAMPA), and phoneme inventory are under `AI/data/dataset_build/artifacts/combined/`. Splits are speaker-disjoint (train 58,235 / val 6,144 / test 4,353).

**Critical gotcha**: the `wav` field in each manifest record preserves each corpus's original layout. Data loaders MUST branch on the `source` field to prepend the right prefix — `seoul` resolves under `AI/data/dataset_build/artifacts/seoul_processed/`, `zeroth_korean` resolves under `AI/data/`. Skipping this branch silently drops one corpus.

Full status, integration plan for `packages/asr/`, and recommended base model (`kresnik/wav2vec2-large-xlsr-korean`) are in [AI/docs/models/asr-dataset-handoff.md](AI/docs/models/asr-dataset-handoff.md). Read §2 before writing any data-loading code.

### FE
Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS, Radix UI. Key routes: `/conversation`, `/games`, `/search`.

### Infra (`Infra/`)
- **Jenkins** — JCasC-driven (`Infra/Jenkins/casc/jenkins.yaml`); all credentials are read from `Infra/Jenkins/.env` and substituted at boot, so the Jenkins volume can be rebuilt as long as `.env` survives. CI/CD entry point at repo root: `Jenkinsfile`.
- **runpod** — `control.sh` / `deploy.py` (RunPod SDK) deploy GPU Pods for speech-worker, whisper-worker, conversation-worker. Production inference target is **RunPod L4 24GB Pod** (not Serverless — Pod mode is required for the WS-style Kafka workers).
- **terraform** — GCP-side infra (provider, vars, outputs in `Infra/terraform/`).
- **kafka** — production Kafka broker config (PLAINTEXT, shared by ai-service on EC2 and all RunPod workers).
- **monitoring** — Prometheus / Grafana stack.

### Documentation index
`AI/docs/` holds the operational/handoff documentation set, organized into subfolders: `contracts/` (be-ai-contract, logging-contracts, user-analytics-spec), `models/` (asr-dataset-handoff, asr-serving-handoff, asr-model-card-v2, gop-calibration-baseline, tts-*), `datasets/` (data-inventory, aihub-dataset-summary), `policies/` (l1-label-sync-policy, monitoring-3metric-policy), `taxonomy/` (scoring-coverage-matrix, phoneme-diagnosis-handoff, 음운변화·조음장애 유형 정의), `features/` (placement-test-spec, conversation-design), `eval/` (matcher-recall-summary, foreignness-signal), and `archive/` (superseded one-off notes). Check it before re-deriving anything about ASR/scoring/feedback behavior.

## Tech Stack

| Layer | Technology |
|---|---|
| FE | Next.js 16.2, React 19, TypeScript 5.7, Tailwind CSS 4, Radix UI |
| BE API | Spring Boot 3.5, Kotlin 1.9 / JVM 21, Spring Cloud Gateway 2025 |
| BE Workers | FastAPI + aiokafka, Pydantic; deployed as RunPod GPU Pods |
| Messaging | Apache Kafka 4.2 (worker transport) |
| Database | PostgreSQL 16, Redis 7.4 |
| AI/ML | Python 3.11, Hydra, Whisper (`large-v3-turbo`), wav2vec2, MFA, g2pK |
| Packaging | npm (FE), Gradle (BE JVM), uv workspace (AI + BE Python workers) |
| Code Quality | ESLint (FE), Ruff + pre-commit (AI), repo-root pre-commit gates L1 sync across AI ↔ BE |
| CI/CD | Jenkins (JCasC) + Jenkinsfile at repo root; RunPod SDK for worker rollouts |

## Git Conventions

Branch naming: `<AREA>/<Type>/<ticket>` where `AREA` ∈ `{FE, BE, AI, Infra}` and `Type` ∈ `{Feat, Chore, Fix, Perf, Docs, ...}` (e.g. `AI/Chore/asr-checkpoint-hf-upload`, `Infra/Perf/buildkit-cache`). Main integration branch: `develop`.

MR template at `.gitlab/merge_request_templates/MR_Convention.md` — review comments use `P1` (must fix) / `P2` (please consider) / `P3` (nit) prefixes.
