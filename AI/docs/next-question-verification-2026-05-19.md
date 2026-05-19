# next_question 약점 주입 — Offline Verification (2026-05-19)

**Owner**: Track C (surface-policy-restore branch)
**Scope**: ai-service ↔ conversation-worker 사이의 약점 prompt 주입 경로
**Status**: ✅ 모든 시나리오 통과 — 아래 §3 참조

이 문서는 `BE/ai-service` 와 `BE/conversation-worker` 가 학습자의 직전
turn 분석 결과(`wordResults`)로부터 L1 시그니처를 추출해 LLM
`system` prompt 에 `[학습자 정보]` 블록으로 주입하는 경로 전체를
오프라인에서 trace 한 결과를 정리한다. Kafka / Redis 를 fake 로
대체해 deterministic 하게 실행했다.

검증의 목표는 다음 두 가지였다:

1. **단방향 흐름**: speech_result → Redis cache → 다음 turn
   conversation_request `priorWordResults` → 워커
   `_build_messages` → LLM 에 가는 system 메시지에 약점 블록이
   실제로 들어가는지.
2. **L1 별 wording**: VI / ZH / JA 세 코호트 각각이 자기 라벨과 drill
   힌트를 정확하게 노출하는지.

## 1. 검증 경로

```text
speech-worker (PRODUCER)
    │  Kafka: speech_response = {jobId, wordResults: [...]}
    ▼
ai-service consumer
    └─> apply_speech_result(job_id, speech_result)
            └─> _finalize_if_complete(job)
                    └─> _store_latest_word_results(sessionId, speech_result)
                            └─> SET conversation:weaknesses:{id} = json(wordResults)  ◀ STEP A

(NEXT TURN — 학습자가 다시 발화)

ai-service conversation_router
    │  prior_word_results = get_session_word_results(sessionId)   ◀ STEP B
    │  conversation_payload["priorWordResults"] = prior_word_results
    ▼  Kafka: conversation_request
conversation-worker pipeline
    └─> _build_messages(req)
            ├─> weaknesses = extract_user_weaknesses(req.priorWordResults)  ◀ STEP C
            ├─> l1_display = display_l1(req.l1)
            └─> system_msg = build_system_message(weaknesses, l1_display)   ◀ STEP D
    │
    ▼  fake LLM client captures `messages` for assertion
LLM (vllm gemma)
```

## 2. 시나리오

| # | L1 | priorWordResults 구성 | 기대 라벨 | 기대 시그니처 |
|---|----|----------------------|----------|--------------|
| 1 | VI | 종성 ㄹ 탈락 2회 (`별`, `물`) | 종성 ㄹ | `VI_CODA_LIQUID_LOSS` |
| 2 | ZH | 평·경·격 혼동 2회 (`가→ㄲ`, `커→ㄱ`) | 평·경·격 구분 | `ZH_LARYNGEAL_3WAY_CONFUSION` |
| 3 | JA | 모음 첨가 2회 (`책`, `밥`) | 모음 첨가 | `JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE` |
| 4 | VI | Top-2 — 종성 ㄹ × 3 + 어두 평음 × 1 | (두 라벨 모두) | 두 시그니처 모두 등장, 빈도순 정렬 |
| 5 | (None) | VI 시그니처 1회, l1 미지정 | 종성 ㄹ (모국어 라인 X) | `VI_CODA_LIQUID_LOSS` (모국어 라인 미노출) |
| 6 | VI | 약점 + history 3턴 | 메시지 순서 보존 검증 | system → history → user 순 |

## 3. 실행 결과

`uv run pytest BE/conversation-worker/tests/test_next_question_l1_trace.py BE/ai-service/tests/test_conversation_weakness_e2e.py -v`

| 컴포넌트 | 파일 | 케이스 수 | 결과 |
|---------|------|----------|------|
| ai-service ↔ Redis round-trip | `BE/ai-service/tests/test_conversation_weakness_e2e.py` | 5 | ✅ |
| conversation-worker prompt injection | `BE/conversation-worker/tests/test_next_question_l1_trace.py` | 6 | ✅ |
| 기존 회귀 (weaknesses / pipeline) | `BE/conversation-worker/tests/test_weaknesses.py` + `test_pipeline.py` | 31 | ✅ |

검증된 invariant:

- **STEP A** (ai-service `_store_latest_word_results`): speech_result
  의 `wordResults` 만 따로 캐싱되고 drills / highlights 는 떨어진다 —
  prompt payload 최소화 유지.
- **STEP B** (ai-service `get_session_word_results`): JSON round-trip
  으로 `phonemeResults[].l1Signature` / `feedback[].l1Signature` 가
  보존된다.
- **STEP C** (worker `extract_user_weaknesses`):
  - VI / ZH / JA 시그니처가 라벨 테이블에서 한국어 라벨로 매핑.
  - Top-K=2 빈도순 정렬, 동률 시 enum 순서.
  - 미등록 시그니처는 silent skip.
- **STEP D** (worker `build_system_message`):
  - `[학습자 정보]` 블록이 base prompt 뒤에 append.
  - 모국어 라인은 l1 가 있을 때만 등장.
  - drill 힌트가 단어로 노출 — LLM 이 next_question 에 자연스럽게
    녹일 풀.
  - `[지시 추가]` 5번 항목으로 LLM 에게 명시.

## 4. 발견된 갭 / 후속 작업

### 4.1 LLM 출력 검증은 본 trace 의 범위 밖

본 검증은 system prompt 까지의 *입력 contract* 만 확인한다. 실제 LLM
이 약점 단어를 next_question 에 녹이느냐는 vllm 인스턴스가 떠 있어야
재현 가능한 별도 평가. 시나리오 4 의 Top-2 가 의도대로 next_question
어휘 분포에 반영되는지는 사용자 평가 단계에서 측정 권고.

### 4.2 약점 0건일 때 silent fallback — 의도된 동작

`extract_user_weaknesses` 가 빈 결과를 반환하면 `build_system_message`
는 base prompt 그대로 돌려준다. 회귀 가드(`test_no_priorWordResults_keeps_base_prompt`)
가 이 동작을 잠가둔다. 첫 turn 이나 L1 시그니처가 하나도 매치 안 된
turn 에서 prompt 가 깨지지 않는다.

### 4.3 drills 응답 명시화 (§7-#9)

`BE/ai-service/app/services/conversation_service.py` 응답에서 현재
drills 필드는 mock 양쪽 호환을 위해 *자동 통과* 형태로만 흘러간다.
ai-service ↔ core-service 컨트랙트 doc 에 명시 추가는 별도 working
session 으로 분리 — 본 trace 의 범위 밖이지만, 약점-기반 drill 풀이
FE 에 도달하는 경로가 conversation_response 의 어디에 사는지는
`AI/docs/be-ai-contract.md` 에 별도로 정리되어야 한다.

### 4.4 L1 라벨/drill 테이블 sync

`BE/conversation-worker/app/core/weaknesses.py::L1_SIGNATURE_LABELS` 와
`BE/speech-worker/app/adapters/labels.py::L1_SIGNATURE_LABELS` 는
의도적으로 중복 — 두 워커가 `bareun-feedback` 까지 안 끌고 다니도록.
신규 시그니처 추가 시 두 테이블 둘 다 손봐야 사용자가 다른 라벨을
보지 않는다. 이 정책은 `AI/docs/l1-label-sync-policy.md` 에 이미 명시.

## 5. 재현 명령

```bash
# 환경
source ~/.local/bareun-env.sh
cd BE/conversation-worker && uv sync --extra dev
cd ../ai-service && uv sync

# trace 테스트만
cd BE/conversation-worker && uv run pytest tests/test_next_question_l1_trace.py -v
cd ../ai-service && uv run pytest tests/test_conversation_weakness_e2e.py -v

# 전체 회귀 (느림)
(cd AI && uv run pytest packages/feedback packages/common -q) && \
  (cd BE/speech-worker && uv run pytest -q) && \
  (cd BE/ai-service && uv run pytest -q) && \
  (cd BE/conversation-worker && uv run pytest -q)
```
