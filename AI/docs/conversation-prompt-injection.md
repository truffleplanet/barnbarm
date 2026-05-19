# Conversation Prompt Injection — 학습자 발음 약점 주입

[ux-flow-audit.md §D.4 / §E.4](ux-flow-audit.md#d4-다음-질문으로--약점-반영-부재)에서 식별된 핵심 갭 — 회화 모드 `next_question` 생성에 학습자 발음 약점이 반영되지 않아 "그냥 LLM 챗봇"이 되어버리는 문제 — 의 직접적 대응. 회화 워커가 직전 turn 의 wordResults 를 받아 약점 시그니처를 집계하고, 시스템 프롬프트에 학습자 정보 블록을 붙여 다음 질문이 약점 단어를 자극하도록 유도한다.

## 1. 약점 데이터 source 결정

**채택: 옵션 A — 학습자 직전 분석 결과만** (옵션 B 누적 통계 폴백은 P1 보류).

| 옵션 | 데이터 | 가용성 | 결정 |
|---|---|---|---|
| **A. 직전 wordResults** | 같은 세션 이전 turn 의 ``phonemeResults[].l1Signature`` / ``feedback[].l1Signature`` | 매 turn 즉시 (Redis 캐시) | **채택** |
| B. 누적 통계 | ``/api/v1/users/analytics`` 의 ``weakL1Signatures`` TOP 5 | 별도 BE 호출 1회 필요 | 보류 |
| C. A + B 혼합 | A 없을 때 B 폴백 | 첫 turn 부터 즉시 주입 가능 | 보류 |

**A 단독 채택 이유**:
- 첫 turn 은 어차피 LLM 이 시나리오 오프닝만 받았으므로 약점 주입할 의미 없음 — 옵션 B 의 "첫 turn 부터 주입" 이점이 회화 UX 에서 약함.
- 누적 통계는 시나리오와 동떨어진 과거 발음 패턴 — 다음 질문에 "과거 약점" 단어를 강제 삽입하면 시나리오 맥락이 깨질 위험.
- 본 사이클은 **회화 prompt 흐름 자체에 약점 주입 슬롯을 만드는** 것이 목표. 데이터 source 는 추후 B/C 로 확장 가능.

폴백 옵션 B 는 별도 사이클에서 ``ai-service/conversation_router`` 에 누적 통계 호출을 추가하면 됨. 워커 측 변경 불요 (``priorWordResults`` 만 다른 source 로 채워주면 동일 로직).

## 2. 변경 파일 목록

| 파일 | 역할 |
|---|---|
| ``BE/conversation-worker/app/core/weaknesses.py`` | 신규 — ``extract_user_weaknesses``, ``WeakSignature``, L1 라벨/드릴 힌트 테이블 |
| ``BE/conversation-worker/app/core/prompt.py`` | ``build_system_message(weaknesses=, l1_display=)`` 시그니처 확장 + ``[학습자 정보]`` 블록 |
| ``BE/conversation-worker/app/core/pipeline.py`` | ``_build_messages`` 에서 약점 추출 + prompt 빌드 호출 |
| ``BE/conversation-worker/app/core/models.py`` | ``ConversationRequest.priorWordResults`` / ``l1`` optional 필드 추가 |
| ``BE/conversation-worker/tests/test_pipeline.py`` | 회귀/주입/no-op 케이스 3개 추가 |
| ``BE/conversation-worker/tests/test_weaknesses.py`` | 신규 — 추출/라벨/메시지 빌더 26개 케이스 |
| ``BE/ai-service/app/services/conversation_service.py`` | wordResults Redis 캐시 (``_store_latest_word_results``), 조회 (``get_session_word_results``), expire cleanup |
| ``BE/ai-service/app/api/routes/conversation_router.py`` | ``priorWordResults`` / ``l1`` 을 ``conversation_request`` 페이로드에 부착 |
| ``BE/ai-service/tests/test_conversation_weakness_store.py`` | 신규 — 저장/조회/cleanup 9개 케이스 |

## 3. Prompt 구조

### 변경 전

```text
You are an expert Korean language tutor and a helpful roleplay partner.
...
[Instructions]
1. Read the prior conversation and the user's latest Korean response.
2. Evaluate ...
3. Stay in character and produce `next_question` to keep the conversation going naturally in Korean.
4. Always respond in STRICT JSON. ...

[Output JSON Format]
{ "eval": { "score": ..., "description": "..." }, "next_question": "..." }
```

### 변경 후 (약점 있을 때만 추가 블록 부착)

```text
You are an expert Korean language tutor ...
[Instructions]
1. ... (변경 없음)
2. ...
3. ...
4. ...

[Output JSON Format]
{ ... }                            # ← 여기까지는 기존과 100% 동일

[학습자 정보]
- 모국어: 베트남어
- 자주 어려워하는 발음:
  · 종성 ㄹ (VI_CODA_LIQUID_LOSS) — 예: 달, 물, 겨울, 하늘
  · 경음 발음 (VI_TENSE_CONSONANT_FAILURE) — 예: 빵, 꿀, 딸기, 쌀

[지시 추가]
5. 위 학습자가 어려워하는 발음을 자연스럽게 자극하는 단어/표현을 1~2개 `next_question`에 포함해.
   예시 단어를 그대로 써도 좋고, 시나리오 맥락에 맞는 다른 단어를 골라도 된다. 어색하지 않게
   녹여 넣는 것이 우선.
```

**키 포인트**:
- 약점 시그니처는 영문 enum 값(``VI_CODA_LIQUID_LOSS``)을 그대로 노출 — LLM 이 학습자 정보 메타임을 식별하기 쉽고 평가 가능. 학습자에게는 한국어 라벨(``종성 ㄹ``)만 보임 (이건 FE 의 발음 결과 패널 라벨과 단일 원천).
- 드릴 힌트 단어는 4개 이내로 자른다 — LLM 이 모두 박아 넣지 않도록.
- ``[Output JSON Format]`` 다음에 블록을 붙여 평가 contract 가 영향받지 않게 분리.

## 4. 세션 누적 store

### Redis 키 명세

| Key | TTL | Value | 라이프사이클 |
|---|---|---|---|
| ``conversation:weaknesses:{sessionId}`` | 3600s (= 세션 TTL) | JSON-encoded ``list[wordResult dict]`` (가장 최근 1 turn 분) | speech_result 도착 시 덮어쓰기, ``expire_conversation_session`` 시 즉시 삭제 |

**왜 hash 가 아니라 single key (string)?**
- 회화 워커는 누적 N turn 합산이 아닌 **최신 1건** 만 보면 충분 — 가장 최근 분석이 학습자의 현 약점을 가장 잘 반영.
- 누적 합산은 LLM prompt 가 길어지고 노이즈가 늘어남. 동률 시 enum 순서로 결정적 정렬되므로 단일 turn 이면 안정적.
- 다음 사이클에서 N turn 누적이 필요해지면 Redis ``LPUSH`` + ``LTRIM`` 으로 무중단 확장 가능 (이 키만 list 로 마이그레이션).

### 흐름

```
[turn N: user audio]
  ai-service.analyze_conversation
    → publish(speech_request)
    → publish(conversation_request, priorWordResults=cached, l1=header)
  speech-worker → wordResults → speech_response
  ai-service._handle_speech_message
    → apply_speech_result
      → _finalize_if_complete (worker1+worker2 둘 다 끝났을 때)
        → _store_latest_word_results(sessionId, speech_result)
          → SET conversation:weaknesses:{sessionId} TTL=3600

[turn N+1: user audio]
  ai-service.analyze_conversation
    → prior_word_results = get_session_word_results(sessionId)  # 채워짐
    → publish(conversation_request, priorWordResults=prior_word_results, l1=header)
  conversation-worker.pipeline._build_messages
    → extract_user_weaknesses(priorWordResults)  # TOP-2 시그니처 추출
    → build_system_message(weaknesses=..., l1_display="베트남어")  # 블록 부착
```

### 캐시 정상화 경로

- 분석 실패 / speech_result 미수신: ``_store_latest_word_results`` 미호출 → 다음 turn 은 이전 사이클 캐시 또는 cache miss 로 폴백.
- Redis 장애: ``_store_latest_word_results`` 의 ``try/except`` 가 흡수 → 워커는 ``priorWordResults=None`` 받음 → 기존 prompt 로 폴백.
- 세션 만료 (3600s): 키 자동 expire, 다음 호출 시 ``get_session_word_results`` returns None.

## 5. 운영 정책 결정

| 항목 | 결정 | 근거 |
|---|---|---|
| 주입 빈도 | **매 답변마다** (cache hit 시) | 워커는 stateless, 매번 ``extract_user_weaknesses`` 호출 비용 미미 (μs 단위 dict 카운트). 매 turn 다른 약점이 surface 가능 → 매번 검토가 자연스러움. |
| TOP-K | **K=2** | 1개면 LLM 이 매번 같은 단어 박을 위험, 3+ 면 시나리오 자연스러움 깨짐. 2개가 자극 다양성 / 시나리오 fit 의 균형점. |
| 빈도 동률 정렬 | **enum 선언 순서** (=taxonomy 문서 순서) | 결정적 — 같은 입력이면 같은 prompt. flaky test 방지. |
| L1 미설정 학습자 | **약점만 노출, 모국어 라인 생략** | 익명/회원가입 안 한 학습자에게도 약점 주입 자체는 가치 있음. |
| 보너스 라벨 (반복 시 의식 유도) | **보류** | "이번엔 [VI_CODA_LIQUID_LOSS] 를 의식해서 답해 보세요" 류 — 학습자 직접 노출은 본 사이클 범위 밖. FE 측 회화 결과 카드에서 보여주는 것이 더 적절 (ux-flow-audit P1 #6 와 묶음). |
| 미설정 시그니처 라벨 | **prompt 노출에서 제외** | ``L1_SIGNATURE_LABELS`` 에 없는 신규 시그니처는 라벨이 없으니 한국어로 보여줄 수 없음. WS3+ 확장 시 ``weaknesses.py`` + speech-worker ``labels.py`` 동시 수정 정책 (DRY 위반은 의도 — 패키지 경계 보존). |
| 드릴 힌트 단어 개수 | **prompt 노출 시 ≤4개** | DRILL_BANK 에는 5~6개 있는 것도 있지만 prompt 가 길어지지 않도록. ``hint_words[:4]`` slice. |

## 6. 회귀 위험 평가

| 위험 | 평가 | 가드 |
|---|---|---|
| 첫 turn 동작 변화 | **없음** — ``priorWordResults=None`` → ``extract_user_weaknesses`` returns ``[]`` → ``build_system_message`` returns base prompt 그대로 | ``test_no_priorWordResults_keeps_base_prompt`` |
| L1 시그니처가 wordResults 에 없을 때 | **없음** — counter 가 비면 빈 list 반환 → base prompt | ``test_priorWordResults_with_no_signature_falls_back`` |
| ai-service ↔ 워커 contract 변경 | **하위 호환** — ``ConversationRequest`` 새 필드 둘 다 optional. mock-ai-worker / 기존 사이클 페이로드도 그대로 통과. | ``ConversationRequest.priorWordResults: ... \| None = None`` |
| 페이로드 사이즈 증가 | **wordResults 1 turn 분** (≈1~5KB). Kafka 메시지 평균 size 가 약간 증가하지만 ``vllm_max_model_len=8192`` 안에 충분히 들어옴. | TOP-K=2, hint_words[:4] slice — prompt 측 사이즈는 ~300byte 추가에 그침 |
| Unknown 시그니처 노출 | **silent skip** — ``L1Signature(sig_str)`` ValueError → ``continue``. speech-worker 가 새 시그니처 surface 해도 워커가 죽지 않음. | ``test_extract_skips_unknown_signature`` |
| Redis 장애 | **silent fallback** — ``_store_latest_word_results`` 가 예외 흡수 → 다음 turn ``priorWordResults=None`` → base prompt | ``except Exception: logger.exception(...)`` |
| mock-ai-worker 경로 | **변경 없음** — mock 도 ``wordResults`` 키로 발행하므로 캐시 자동 채움. mock 데이터의 ``l1Signature`` 가 없으면 base prompt 폴백. | ``_store_latest_word_results`` 가 list/empty 가드 |
| 패키지 의존 추가 | **없음** — ``bareun-common.taxonomy`` 외 새 의존성 없음. ``bareun-feedback`` (jiwer 종속) 끌고 오지 않음. | ``weaknesses.py`` 가 라벨/드릴을 flat 테이블로 vendor in |

### 단일 원천 어긋남 리스크

``L1_SIGNATURE_LABELS`` 와 ``DRILL_HINTS`` 는 ``BE/speech-worker/app/adapters/labels.py`` 및 ``AI/packages/feedback/src/bareun_feedback/templates.py`` 의 부분 복사. 새 시그니처 추가 시 세 곳 모두 갱신해야 학습자가 보는 한국어 라벨과 LLM prompt 의 영문 라벨이 매치. 이를 강제하는 lint 는 본 사이클 범위 밖 (별도 사이클: ``scripts/check_label_sync.py`` 같은 검증 스크립트 추가).

## 7. 다음 사이클 후보

1. **L1-aware 시나리오 random pick** — ``BE/core-service/ConversationService.kt:30`` 의 ``findRandomByCategory`` 를 ``findRandomByCategoryAndL1`` 로 확장. 본 사이클의 약점 주입과 결합되면 "초급 베트남어 화자에게 종성 ㄹ 의식 시나리오만 매칭" 같은 강한 큐레이션 가능. (ux-flow-audit #4)
2. **누적 통계 폴백 (옵션 B)** — 세션 캐시 miss 시 ``GET /api/v1/users/analytics`` 의 ``weakL1Signatures`` 를 가져와 priorWordResults 대신 직접 ``WeakSignature[]`` 페이로드 전달. 첫 turn 부터 약점 주입.
3. **회화 결과 카드 — Top-3 약점 음소 요약** — FE 측 신규 컴포넌트. 본 사이클은 LLM 만 보지만, 학습자에게도 명시적 노출 (ux-flow-audit P1 #6).
4. **L1 라벨 동기화 lint** — ``weaknesses.py`` / ``labels.py`` / ``templates.py`` 의 키 차이를 검증하는 ``scripts/check_label_sync.py`` 추가.
