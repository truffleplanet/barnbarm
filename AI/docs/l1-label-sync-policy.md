# L1Signature 라벨 동기화 정책

## 개요

`L1Signature` enum은 학습자 L1별 발음 오류 패턴을 정의하는 핵심 데이터 계약이다.
신규 시그니처를 추가하거나 기존 시그니처를 변경할 때 **6개 파일을 동시에 갱신해야** 하며,
일부만 갱신되면 학습자에게 한국어 라벨 누락, 매칭 실패, 드릴 단어 부재가 발생한다.

---

## 동기화 대상 6개 파일

| # | 파일 | 역할 |
|---|------|------|
| 1 | `AI/packages/common/src/bareun_common/taxonomy.py` | **Source of truth** — `L1Signature` enum 정의 |
| 2 | `AI/packages/feedback/src/bareun_feedback/l1_signatures.py` | `PATTERNS` tuple — 음소 오류 패턴 매칭 |
| 3 | `AI/packages/feedback/src/bareun_feedback/templates.py` | `L1_MESSAGES`, `DRILL_BANK` — 메시지/드릴 단어 |
| 4 | `BE/speech-worker/app/adapters/labels.py` | `L1_SIGNATURE_LABELS` — speech-worker 한국어 라벨 |
| 5 | `BE/conversation-worker/app/core/weaknesses.py` | `L1_SIGNATURE_LABELS`, `DRILL_HINTS` — conversation-worker 라벨/드릴 |
| 6 | `BE/core-service/.../user/util/L1SignatureLabels.kt` | Kotlin `LABELS` map — core-service 한국어 라벨 |

---

## 의도된 비활성 시그니처 (화이트리스트)

아래 3종은 enum에 선언돼 있으나 현재 활성화하지 않는다. F0/duration 피처가
없는 현 ASR로는 prosodic 패턴을 감지할 수 없어 placholder로만 존재한다.
lint 검사에서 missing으로 판정하지 않는다.

| 시그니처 | 이유 |
|----------|------|
| `ZH_TONAL_INTERFERENCE` | Mandarin 성조 간섭 — prosodic P2 |
| `JA_MORA_TIMING` | Japanese 모라 타이밍 — prosodic P2 |
| `VI_TONAL_INTERFERENCE` | Vietnamese 성조 간섭 — prosodic P2 |

미래에 prosody-aware 매처를 도입할 때 화이트리스트에서 제거하고 6개 파일 모두에 추가한다.

---

## lint 실행 명령

```bash
cd AI
uv run python scripts/check_l1_label_sync.py
```

### exit code 의미

| exit code | 의미 |
|-----------|------|
| `0` | 모든 파일 완전 동기화 (missing/orphan 0건) |
| `1` | 차이 발견 — missing > 0 또는 orphan > 0 |

**missing**: `L1Signature` enum에 있는데 해당 파일에 없는 시그니처
**orphan**: 해당 파일에 있는데 enum에 없는 시그니처 (오타, 삭제된 항목 등)

### 출력 예시

```
L1Signature 동기화 검사 결과
  Source of truth: AI/packages/common/src/bareun_common/taxonomy.py
  Active enum 멤버: 36 개 (화이트리스트 3 개 제외 → 검사 대상 33 개)

파일                                 MISSING   ORPHAN     OK
--------------------------------------------------------------------
l1_signatures.py                           -        -     33
templates.py                               -        -     33
labels.py (speech-worker)                  -        -     33
weaknesses.py (conv-worker)                -        -     33
L1SignatureLabels.kt                       -        -     33
--------------------------------------------------------------------
합계                                       -        -

화이트리스트(의도적 비활성): ['JA_MORA_TIMING', 'VI_TONAL_INTERFERENCE', 'ZH_TONAL_INTERFERENCE']

모든 파일이 완전히 동기화돼 있습니다. (exit 0)
```

---

## 신규 L1Signature 추가 절차

1. `taxonomy.py`에 enum 멤버 추가 (source of truth)
2. `l1_signatures.py`에 `L1Pattern` 1개 이상 추가 (매칭 로직)
3. `templates.py`에 `L1_MESSAGES` 키 + `DRILL_BANK` 키 추가
4. `labels.py`에 `L1_SIGNATURE_LABELS` 키 추가
5. `weaknesses.py`에 `L1_SIGNATURE_LABELS` 키 + `DRILL_HINTS` 키 추가
6. `L1SignatureLabels.kt`에 `LABELS` mapOf 항목 추가
7. lint 실행: `cd AI && uv run python scripts/check_l1_label_sync.py`
8. exit 0 확인 후 MR 제출

시그니처가 prosodic P2 플레이스홀더라면 화이트리스트(`INTENTIONAL_INACTIVE`)에도 추가한다.

---

## CI 통합 (완료)

pre-commit hook과 GitLab CI가 리포지토리 루트에 설정되어 있습니다.

### pre-commit — 설치 및 사용

```bash
# 1. pre-commit 설치 (1회)
pip install pre-commit

# 2. git hook 등록 (클론 후 1회)
pre-commit install

# 3. 이후 git commit 시 자동 실행됩니다.
# 수동 전체 실행:
pre-commit run --all-files

# L1 sync만 단독 실행:
pre-commit run l1-label-sync --all-files
```

등록된 hook (`.pre-commit-config.yaml`):

| hook id | 트리거 파일 | 명령 |
|---------|------------|------|
| `l1-label-sync` | taxonomy.py, l1_signatures.py, templates.py, labels.py, weaknesses.py, L1SignatureLabels.kt | `uv run python scripts/check_l1_label_sync.py` |
| `ai-ruff-lint` | `AI/**/*.py` | `uv run ruff check . --fix` |
| `fe-eslint` | `FE/bareunbaleum/**/*.{ts,tsx,js,jsx}` | `npm run lint` |

### 실패 시 fix workflow

1. 터미널 출력의 `[MISSING]` / `[ORPHAN]` 목록을 확인한다.
2. `AI/docs/l1-label-sync-policy.md` §"신규 L1Signature 추가 절차"에 따라 6개 파일을 갱신한다.
3. `cd AI && uv run python scripts/check_l1_label_sync.py` 로 exit 0 확인.
4. `git add <수정된 파일들> && git commit` 재시도.

### GitLab CI — jobs (`.gitlab-ci.yml`)

GitLab CI는 Jenkinsfile(build/deploy)과 별도로 lint/test를 담당합니다.

| job | stage | 트리거 | 이미지 |
|-----|-------|--------|--------|
| `ai-l1-label-sync` | lint | L1 관련 6개 파일 변경 | python:3.11-slim |
| `ai-ruff-lint` | lint | `AI/**/*.py` | python:3.11-slim |
| `fe-eslint` | lint | `FE/bareunbaleum/**` | node:20-alpine |
| `ai-tests` | test | `AI/**/*.py` | python:3.11-slim |
| `be-ai-service-tests` | test | `BE/ai-service/**` | python:3.11-slim |
| `be-speech-worker-tests` | test | `BE/speech-worker/**` | python:3.11-slim |
| `be-conversation-worker-tests` | test | `BE/conversation-worker/**` | python:3.11-slim |
| `be-core-service-tests` | test | `BE/core-service/src/**` | eclipse-temurin:21-jdk-alpine |

`ai-tests`는 GPU 의존 테스트를 `-m "not gpu"` 마커로 제외하여 CPU 전용 runner에서 실행됩니다.

---

## 관련 문서

- `AI/docs/be-ai-contract.md` — BE↔AI 데이터 계약 (feedback[].type 룩업)
- `AI/packages/common/src/bareun_common/taxonomy.py` — 전체 분류 체계
- `AI/scripts/check_l1_label_sync.py` — lint 스크립트 본체
- `AI/scripts/tests/test_check_l1_label_sync.py` — 유닛/통합 테스트
