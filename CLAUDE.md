# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**바른발음 (Bareun Baleum)** — Korean pronunciation AI coach with phoneme-level analysis, L1-based personalized feedback, and gamification. Monorepo with four top-level modules: `FE/`, `BE/`, `AI/`, `Infra/`.

## Commands

### Frontend (`FE/bareunbaleum/`)
```bash
npm install
npm run dev       # development server
npm run build     # production build
npm run lint      # ESLint
```

### Backend (`BE/`)
```bash
# Start local infra (PostgreSQL 16, Redis 7.4.1, services)
docker-compose -f BE/docker-compose.local.yaml up

# Core Service (Spring Boot, port 8081)
cd BE/core-service && ./gradlew bootRun

# API Gateway (Spring Cloud Gateway, port 8080)
cd BE/api-gateway && ./gradlew bootRun
```

### AI (`AI/`)
```bash
make setup                                   # uv sync + pre-commit install
make fmt                                     # ruff format
make lint                                    # ruff check --fix
make test                                    # pytest
make train MODULE=asr ARGS="model=wav2vec2_xlsr"  # Hydra-based training
```
**Python version must be 3.11** (Hydra compatibility constraint).

## Architecture

### Service Topology
```
Browser → API Gateway (8080) → Core Service (8081) ←→ PostgreSQL / Redis
                                     ↓
                              AI Service (FastAPI) ←→ AI packages
```

### BE Microservices
- **api-gateway** — Spring Cloud Gateway; routing and security
- **core-service** — Spring Boot 3.5 / Kotlin; business logic, domains: `user`, `pronunciation`, `speech`, `game`, `conversation`
- **ai-service** — FastAPI wrapper around AI inference; imports schemas from `AI/packages/common`

Spring profiles: `application-local.yaml` for local dev (set via `SPRING_PROFILES_ACTIVE=local`).

### AI Python Monorepo (`AI/packages/`)
Managed with `uv` workspace. Six packages, listed in dependency order:

| Package | Role |
|---|---|
| `bareun-common` | Shared Pydantic schemas, audio utilities, module registry |
| `bareun-g2p` | Grapheme-to-phoneme (Korean characters → jamo) |
| `bareun-tts` | Reference audio synthesis |
| `bareun-asr` | Speech recognition — Korean phoneme (K-SAMPA) via wav2vec2; Whisper for word-level |
| `bareun-scoring` | Pronunciation scoring (GOP / wav2vec2) |
| `bareun-feedback` | L1-based feedback generation (rule-based + LLM) |

Config management uses **Hydra** (`configs/`); experiment tracking uses **W&B**. Entry point: `scripts/train.py module=<MODULE>`.

### Data Contract
`AI/packages/common/src/bareun_common/schemas.py` is the single source of truth for inter-service data types (`G2PResult`, `ASRResult`, `ScoringResult`, `FeedbackMessage`). BE's ai-service must import from this module — never duplicate these schemas.

### ASR Dataset
Korean phoneme training data lives in `AI/data/` (gitignored). Combined manifests, vocab (39 entries, K-SAMPA), and phoneme inventory are under `AI/data/dataset_build/artifacts/combined/`. Splits are speaker-disjoint (train 58,235 / val 6,144 / test 4,353).

**Critical gotcha**: the `wav` field in each manifest record preserves each corpus's original layout. Data loaders MUST branch on the `source` field to prepend the right prefix — `seoul` resolves under `AI/data/dataset_build/artifacts/seoul_processed/`, `zeroth_korean` resolves under `AI/data/`. Skipping this branch silently drops one corpus.

Full status, integration plan for `packages/asr/`, and recommended base model (`kresnik/wav2vec2-large-xlsr-korean`) are in [AI/docs/asr-dataset-handoff.md](AI/docs/asr-dataset-handoff.md). Read §2 before writing any data-loading code.

### FE
Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS, Radix UI. Key routes: `/conversation`, `/games`, `/search`.

## Tech Stack

| Layer | Technology |
|---|---|
| FE | Next.js 16.2, React 19, TypeScript 5.7, Tailwind CSS, Radix UI |
| BE API | Spring Boot 3.5, Kotlin 1.9, Spring Cloud Gateway 2025 |
| BE Inference | FastAPI, Uvicorn, Pydantic, SQLModel |
| Database | PostgreSQL 16, Redis 7.4 |
| AI/ML | Python 3.11, Hydra, Whisper, wav2vec2, MFA, g2pK |
| Packaging | npm (FE), Gradle (BE), uv workspace (AI) |
| Code Quality | ESLint (FE), Ruff + pre-commit (AI) |

## Git Conventions

Branch naming: `<AREA>/Feat/<ticket>`, `<AREA>/Chore/<ticket>`, `<AREA>/Fix/<ticket>` where `AREA` ∈ `{FE, BE, AI}`.  
Main integration branch: `develop`. MR templates in `.gitlab/merge_request_templates/`.
