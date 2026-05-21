> 이 문서는 **conversation-l1-aware.md + conversation-prompt-injection.md를 통합한 것**입니다.

# 회화 모드 설계: L1-aware 시나리오 피킹 & 발음 약점 프롬프트 주입

## 목차

1. [배경 및 설계 목표](#1-배경-및-설계-목표)
2. [DB 스키마: L1/난이도 메타데이터 칼럼](#2-db-스키마-l1난이도-메타데이터-칼럼)
3. [L1-aware 가중 랜덤 시나리오 피킹](#3-l1-aware-가중-랜덤-시나리오-피킹)
4. [발음 약점 프롬프트 주입](#4-발음-약점-프롬프트-주입)
5. [Redis 세션 캐시 설계](#5-redis-세션-캐시-설계)
6. [마이그레이션 이력 (Flyway V4 → V7)](#6-마이그레이션-이력-flyway-v4--v7)
7. [운영 정책 및 회귀 위험 평가](#7-운영-정책-및-회귀-위험-평가)
8. [변경 파일 목록](#8-변경-파일-목록)
9. [다음 사이클 후보](#9-다음-사이클-후보)

---

## 1. 배경 및 설계 목표

### 1-1. L1-aware 시나리오 피킹 문제 (conversation-l1-aware.md 원출처)

`ConversationService.createSession()` 이 기존에는 `findRandomByCategory(category)` 를 단순 랜덤으로 호출했다. 학습자의 L1(모국어) 정보를 전혀 반영하지 않아 베트남 학습자와 일본 학습자가 동일한 풀에서 동일한 확률로 시나리오를 받는 문제가 있었다. P3 사이클에서 L1-aware 가중 랜덤 픽이 도입됐다.

### 1-2. 발음 약점 미반영 문제 (conversation-prompt-injection.md 원출처)

ux-flow 분석(§D.4 / §E.4) 에서 식별된 핵심 갭 — 회화 모드 `next_question` 생성에 학습자 발음 약점이 반영되지 않아 "그냥 LLM 챗봇"이 되어버리는 문제 — 의 직접적 대응. 회화 워커가 직전 turn 의 wordResults 를 받아 약점 시그니처를 집계하고, 시스템 프롬프트에 학습자 정보 블록을 붙여 다음 질문이 약점 단어를 자극하도록 유도한다.

---

## 2. DB 스키마: L1/난이도 메타데이터 칼럼

`conversation_datasets` 테이블에 두 칼럼이 추가된다 (Flyway `V4`).

| 칼럼 | 타입 | nullable | 기본값 | 설명 |
|---|---|---|---|---|
| `target_l1` | VARCHAR | YES | NULL | 특정 L1 학습자에게 특화된 시나리오. `VIETNAM` / `JAPAN` / `CHINA` 또는 NULL(공통 풀) |
| `difficulty` | VARCHAR | YES | NULL | 시나리오 난이도. `BEGINNER` / `INTERMEDIATE` / `ADVANCED` 또는 NULL(미지정) |

기존 row 는 모두 NULL 로 유지 → 공통 풀로 동작 (회귀 없음).

### 엔티티 매핑

```kotlin
// ConversationDataset.kt
@Column(name = "target_l1")
@Enumerated(EnumType.STRING)
var targetL1: NationalCode? = null   // VIETNAM | JAPAN | CHINA | null

@Column(name = "difficulty")
@Enumerated(EnumType.STRING)
var difficulty: Difficulty? = null   // BEGINNER | INTERMEDIATE | ADVANCED | null
```

### Flyway V4 마이그레이션

파일: `BE/core-service/src/main/resources/db/migration/V4__add_l1_metadata_to_conversation_datasets.sql`

```sql
ALTER TABLE conversation_datasets
    ADD COLUMN target_l1  VARCHAR NULL DEFAULT NULL,
    ADD COLUMN difficulty  VARCHAR NULL DEFAULT NULL;

CREATE INDEX IF NOT EXISTS idx_conversation_datasets_target_l1
    ON conversation_datasets (target_l1)
    WHERE target_l1 IS NOT NULL;
```

nullable + default null 이므로 기존 row 에 대해 별도 데이터 변환 불필요.

---

## 3. L1-aware 가중 랜덤 시나리오 피킹

### 3-1. 가중치 알고리즘

`ConversationDatasetRepository.findRandomByCategoryAndL1Preference()` 가 PostgreSQL native query 로 실행한다.

| 조건 | weight |
|---|---|
| `target_l1` = 요청 L1 **AND** `difficulty` = 요청 난이도 | 4 |
| `target_l1` = 요청 L1 (difficulty 불일치 또는 NULL) | 3 |
| `target_l1` = NULL AND `difficulty` = 요청 난이도 | 2 |
| `target_l1` = NULL AND `difficulty` = NULL (공통 풀) | 1 |
| `target_l1` = 다른 L1 | 0 → **제외** (WHERE 절) |

ORDER BY 절에서 `weight * RANDOM() DESC LIMIT 1` 로 확률적 가중 픽을 구현한다. 가중치가 높은 시나리오가 낮은 시나리오보다 기대값상 우선 선택되지만 매 호출은 여전히 확률적이다.

### 3-2. cold start 동작

모든 `target_l1 = NULL` 인 상태에서도 알고리즘은 정상 동작한다. WHERE 절 필터링 시 `target_l1 IS NULL OR preferredL1 IS NULL OR target_l1 = preferredL1` 조건으로 null row 는 항상 후보에 포함된다. weight = 1 로 균등 랜덤.

### 3-3. 서비스 호출 흐름

```
ConversationController.createSession(category, authentication?)
  └── authentication?.principal → userId (null if unauthenticated)
        └── ConversationService.createSession(category, userId)
              ├── userId != null
              │     └── userRepository.findById(userId)?.nationalCode
              │           ├── nationalCode != null
              │           │     └── findRandomByCategoryAndL1Preference(category, "VIETNAM", null)
              │           └── nationalCode == null
              │                 └── findRandomByCategory(category)  [폴백]
              └── userId == null
                    └── findRandomByCategory(category)  [폴백]
```

P3.16 사이클부터 `preferredDifficulty` 는 `User.placementLevel?.name` 으로 채워진다. placement 미완료(`placementLevel=null`) 사용자는 기존과 동일하게 null 로 전달된다.

#### preferredDifficulty 연결 후 시나리오

```
ConversationService.createSession(category, userId)
  └── user = userRepository.findById(userId)
        ├── nationalCode = user?.nationalCode         (L1 가중치)
        └── preferredDifficulty = user?.placementLevel?.name  (레벨 가중치)
              ├── nationalCode != null OR preferredDifficulty != null
              │     └── findRandomByCategoryAndL1Preference(category, nationalCode?.name, preferredDifficulty)
              └── 둘 다 null (비로그인 / L1 미설정 / placement 미완료 동시)
                    └── findRandomByCategory(category)  [폴백]
```

`nationalCode=null + placementLevel!=null` 조합(국적 미설정이지만 진단 완료 사용자)도 `findRandomByCategoryAndL1Preference(preferredL1=null, preferredDifficulty="BEGINNER")` 로 difficulty 가중치만 적용된다.

---

## 4. 발음 약점 프롬프트 주입

### 4-1. 약점 데이터 source 결정

**채택: 옵션 A — 학습자 직전 분석 결과만** (옵션 B 누적 통계 폴백은 P1 보류).

| 옵션 | 데이터 | 가용성 | 결정 |
|---|---|---|---|
| **A. 직전 wordResults** | 같은 세션 이전 turn 의 `phonemeResults[].l1Signature` / `feedback[].l1Signature` | 매 turn 즉시 (Redis 캐시) | **채택** |
| B. 누적 통계 | `/api/v1/users/analytics` 의 `weakL1Signatures` TOP 5 | 별도 BE 호출 1회 필요 | 보류 |
| C. A + B 혼합 | A 없을 때 B 폴백 | 첫 turn 부터 즉시 주입 가능 | 보류 |

**A 단독 채택 이유**:
- 첫 turn 은 어차피 LLM 이 시나리오 오프닝만 받았으므로 약점 주입할 의미 없음 — 옵션 B 의 "첫 turn 부터 주입" 이점이 회화 UX 에서 약함.
- 누적 통계는 시나리오와 동떨어진 과거 발음 패턴 — 다음 질문에 "과거 약점" 단어를 강제 삽입하면 시나리오 맥락이 깨질 위험.
- 본 사이클은 **회화 prompt 흐름 자체에 약점 주입 슬롯을 만드는** 것이 목표. 데이터 source 는 추후 B/C 로 확장 가능.

폴백 옵션 B 는 별도 사이클에서 `ai-service/conversation_router` 에 누적 통계 호출을 추가하면 됨. 워커 측 변경 불요 (`priorWordResults` 만 다른 source 로 채워주면 동일 로직).

### 4-2. Prompt 구조

#### 변경 전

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

#### 변경 후 (약점 있을 때만 추가 블록 부착)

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
- 약점 시그니처는 영문 enum 값(`VI_CODA_LIQUID_LOSS`)을 그대로 노출 — LLM 이 학습자 정보 메타임을 식별하기 쉽고 평가 가능. 학습자에게는 한국어 라벨(`종성 ㄹ`)만 보임 (FE 발음 결과 패널 라벨과 단일 원천).
- 드릴 힌트 단어는 4개 이내로 자른다 (`hint_words[:4]` slice) — LLM 이 모두 박아 넣지 않도록.
- `[Output JSON Format]` 다음에 블록을 붙여 평가 contract 가 영향받지 않게 분리.

### 4-3. 운영 정책 결정

| 항목 | 결정 | 근거 |
|---|---|---|
| 주입 빈도 | **매 답변마다** (cache hit 시) | 워커는 stateless, 매번 `extract_user_weaknesses` 호출 비용 미미 (μs 단위 dict 카운트). |
| TOP-K | **K=2** | 1개면 LLM 이 매번 같은 단어 박을 위험, 3+ 면 시나리오 자연스러움 깨짐. |
| 빈도 동률 정렬 | **enum 선언 순서** (=taxonomy 문서 순서) | 결정적 — 같은 입력이면 같은 prompt. flaky test 방지. |
| L1 미설정 학습자 | **약점만 노출, 모국어 라인 생략** | 익명/회원가입 안 한 학습자에게도 약점 주입 자체는 가치 있음. |
| 보너스 라벨 (반복 시 의식 유도) | **보류** | FE 측 회화 결과 카드에서 보여주는 것이 더 적절 (ux-flow-audit P1 #6 와 묶음). |
| 미설정 시그니처 라벨 | **prompt 노출에서 제외** | `L1_SIGNATURE_LABELS` 에 없는 신규 시그니처는 라벨이 없으니 한국어로 보여줄 수 없음. |
| 드릴 힌트 단어 개수 | **prompt 노출 시 ≤4개** | DRILL_BANK 에는 5~6개 있는 것도 있지만 prompt 가 길어지지 않도록. |

---

## 5. Redis 세션 캐시 설계

### Redis 키 명세

| Key | TTL | Value | 라이프사이클 |
|---|---|---|---|
| `conversation:weaknesses:{sessionId}` | 3600s (= 세션 TTL) | JSON-encoded `list[wordResult dict]` (가장 최근 1 turn 분) | speech_result 도착 시 덮어쓰기, `expire_conversation_session` 시 즉시 삭제 |

**single key 선택 이유**: 회화 워커는 누적 N turn 합산이 아닌 **최신 1건** 만 보면 충분 — 가장 최근 분석이 학습자의 현 약점을 가장 잘 반영. 누적 합산은 LLM prompt 가 길어지고 노이즈가 늘어남. 다음 사이클에서 N turn 누적이 필요해지면 Redis `LPUSH` + `LTRIM` 으로 무중단 확장 가능.

### 데이터 흐름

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

- 분석 실패 / speech_result 미수신: `_store_latest_word_results` 미호출 → 다음 turn 은 이전 사이클 캐시 또는 cache miss 로 폴백.
- Redis 장애: `_store_latest_word_results` 의 `try/except` 가 흡수 → 워커는 `priorWordResults=None` 받음 → 기존 prompt 로 폴백.
- 세션 만료 (3600s): 키 자동 expire, 다음 호출 시 `get_session_word_results` returns None.

---

## 6. 마이그레이션 이력 (Flyway V4 → V7)

### V4 — 칼럼 추가

파일: `db/migration/V4__add_l1_metadata_to_conversation_datasets.sql`

칼럼/인덱스 추가 (§2 참조).

### V5 — 자동 백필

파일: `db/migration/V5__backfill_conversation_dataset_l1_metadata.sql`

V4 이후 기존 90개 시나리오가 모두 NULL 상태여서 cold-start 폴백으로만 동작. V5 마이그레이션으로 자동 추정 백필 수행.

#### V5 target_l1 매칭 규칙

시나리오 `question` 텍스트에 L1-특화 자극어가 **독립 어절** 로 포함된 경우에만 태깅. 두 개 이상의 L1에 동시 매칭되는 시나리오는 `target_l1 = NULL` 일반 풀 유지.

| L1 | 자극 패턴 | SQL LIKE 조건 예시 | 매칭 근거 |
|---|---|---|---|
| VIETNAM | VI_CODA_LIQUID_LOSS (종성 ㄹ) | `%가는 길을%` | '길' 종성 ㄹ 탈락 연습 |
| VIETNAM | VI_TENSE_CONSONANT_FAILURE (경음) | `%짐을%` | '짐' ㅈ 경음 연습 |
| VIETNAM | VI_CODA_NASAL_MERGER (종성 비음) | `%신고 전화를%`, `%전화로 변경%` 등 | '전화' ㄴ→ㅇ 종성 비음 구분 |
| JAPAN | JA_VOWEL_EPENTHESIS (모음 첨가) | `% 책의%`, `% 책을%` | '책' 받침 뒤 모음 첨가 오류 |
| JAPAN | JA_VOWEL_EPENTHESIS (모음 첨가) | `%처방받은 약의%` | '약' 받침 뒤 모음 첨가 오류 |
| CHINA | ZH_LIQUID_RETROFLEX (ㄹ 권설음) | `% 사람에게%`, `% 사람이%` | '사람' 의 ㄹ 권설음화 |
| CHINA | ZH_LIQUID_RETROFLEX (ㄹ 권설음) | `%렌터카%`, `%라켓%` | 어두 ㄹ 권설음화 |
| CHINA | ZH_CODA_NASAL_MERGE_N_NG (ㄴ/ㅇ 혼동) | `% 방이%` | '방' 종성 ㅇ 혼동 |

#### V5 difficulty 자동 추정 (글자수 기준)

```sql
BEGINNER     : length(question) <= 42
INTERMEDIATE : 42 < length(question) <= 52
ADVANCED     : length(question) > 52
```

#### V5 예상 백필 결과 (90개)

| 메타 | 값 | 개수 |
|---|---|---|
| target_l1 | VIETNAM | 7 |
| target_l1 | JAPAN | 2 |
| target_l1 | CHINA | 5 |
| target_l1 | NULL (일반 풀) | 76 |
| difficulty | BEGINNER | 11 |
| difficulty | INTERMEDIATE | 60 |
| difficulty | ADVANCED | 19 |

검증 쿼리: `db/migration/V5_dry_run_select.sql`

### V7 — ZH/JA 확장 백필 + 신규 INSERT

파일: `db/migration/V7__expand_conversation_dataset_l1_metadata.sql`

V5 후 ZH 5건 / JA 2건으로 빈약. ZH/JA TOP 시그니처 smoke 분석 기반으로 추가 큐레이션.

#### ZH/JA TOP 매처 시그니처

| L1 | 시그니처 | utt % | 자극 어휘 예시 |
|---|---|---:|---|
| ZH | ZH_LARYNGEAL_3WAY_CONFUSION | 36% | 가격, 교통, 카드, 고장 |
| ZH | ZH_LIQUID_RETROFLEX | 26% | 렌트, 레스토랑, 자료, 리뷰 |
| ZH | ZH_FINAL_STOP_RELEASE | 24% | 직접, 적금, 연락 |
| ZH | ZH_CODA_NASAL_MERGE_N_NG | 10% | 영수증, 송금, 공연, 강의 |
| JA | JA_LARYNGEAL_3WAY_CONFUSION | 26% | 가방, 가격, 가장, 가까운 |
| JA | JA_LIQUID_LATERAL | 24% | 복용, 열차, 번호 |
| JA | JA_VOWEL_EO_O_MERGER | 20% | 보증금, 소득, 공제 |
| JA | JA_GLIDE_DROP | 18% | 야외, 요가 |
| JA | JA_CODA_NASAL_TO_N | 18% | 발표, 연습, 근방, 공간 |

#### V7 추가 백필 규칙 (일부)

| L1 | 시그니처 | SQL LIKE 조건 | 매칭 근거 |
|---|---|---|---|
| CHINA | ZH_LARYNGEAL_3WAY | `%과일 가격을%` | '가격' 가·까·카 3-way |
| CHINA | ZH_CODA_NASAL_MERGE | `%영수증을%` | '영수증' 종성 ㅇ 혼동 |
| CHINA | ZH_FINAL_STOP_RELEASE | `%적금 상품%` | '적금' 종성 ㄱ 미파 |
| JAPAN | JA_SIBILANT_TENSE | `%사이즈를%` | '사이즈' ㅅ/ㅆ 구분 |
| JAPAN | JA_CODA_NASAL_TO_N | `%잔액이 부족하다는%` | '충전' 종성 ㅇ→ㄴ |
| JAPAN | JA_GLIDE_DROP | `%요리 학원에서%` | '요리' ㅛ 활음 탈락 |

#### V7 multi-L1 제외 목록

| 시나리오 | 충돌 L1 |
|---|---|
| '길에서 사람이 쓰러진' | VI(길) + ZH(사람) |
| '이번 달 책에 대한 감상' | VI(달) + JA(책) |
| '약을 과다 복용한 사람' | JA(약) + ZH(사람) |
| '학교 도서관에서 특정 자료 대출' | JA(학교) + ZH(자료) |
| '소화제를 추천해달라고' | JA(ㅅ/ㅆ 소) + ZH(소/사 권설음 ambig.) → NULL 유지 |

#### V7 예상 결과

| | V5 이후 | V7 이후 | 변화 |
|---|---:|---:|---:|
| CHINA | 5 | 20 | +15 |
| JAPAN | 2 | 17 | +15 |
| VIETNAM | 7 | 7 | 0 |
| NULL (일반 풀) | 76 | 66 | -10 |
| 총 시나리오 | 90 | 110 | +20 |

difficulty 분포 (V7 후, 110개): BEGINNER 11 / INTERMEDIATE 67 / ADVANCED 32

#### V7 DRY-RUN 검증 쿼리

```sql
-- [DRY-1] target_l1 분포 (기대: CHINA 20 / JAPAN 17 / VIETNAM 7 / NULL 66)
SELECT COALESCE(target_l1, 'NULL') AS target_l1, COUNT(*) AS cnt
FROM conversation_datasets GROUP BY target_l1 ORDER BY 1;

-- [DRY-2] 일반 풀 크기 (기대: 66)
SELECT COUNT(*) FROM conversation_datasets WHERE target_l1 IS NULL;

-- [DRY-3] category × target_l1 매트릭스
SELECT category,
       SUM(CASE WHEN target_l1 = 'CHINA'   THEN 1 ELSE 0 END) AS ZH,
       SUM(CASE WHEN target_l1 = 'JAPAN'   THEN 1 ELSE 0 END) AS JA,
       SUM(CASE WHEN target_l1 = 'VIETNAM' THEN 1 ELSE 0 END) AS VI,
       SUM(CASE WHEN target_l1 IS NULL     THEN 1 ELSE 0 END) AS general
FROM conversation_datasets GROUP BY category ORDER BY category;
```

#### 향후 V9, V11 운영자 보강 패턴

1. **V9 — VI 재보강**: `VI_DIPHTHONG_UI_FAILURE`, `VI_NORTHERN_R_FRICATIVE` 등 미점화 매처 자극어 추가. `ㅢ` 포함 시나리오가 현재 0개이므로 LEISURE/SHOPPING에 1~2개 신규 추가.
2. **V9 — ZH 표본 확대 매처 재평가**: `ZH_CODA_NASAL_CONFUSION` (n=50 미점화) n=200 smoke 확장 후 충분히 점화되면 SQL 패턴 추가.
3. **V11 — A/B 분기 준비**: `target_l1 = 'CHINA' OR target_l1 IS NULL` 가중치(현재 3×/1×)를 변경하는 A/B 실험 인프라 구축 시 §3-1 가중치 표 업데이트.
4. **운영 UI 큐레이션**: 신규 시나리오 INSERT 시 `target_l1` + `difficulty` 수동 지정, 잘못 태깅 시 `UPDATE SET target_l1 = NULL WHERE id = ?`, 각 L1 최소 15개 유지 권장.

---

## 7. 운영 정책 및 회귀 위험 평가

### 회귀 위험 평가

| 위험 | 평가 | 가드 |
|---|---|---|
| 첫 turn 동작 변화 | **없음** — `priorWordResults=None` → `extract_user_weaknesses` returns `[]` → base prompt 그대로 | `test_no_priorWordResults_keeps_base_prompt` |
| L1 시그니처가 wordResults 에 없을 때 | **없음** — counter 가 비면 빈 list 반환 → base prompt | `test_priorWordResults_with_no_signature_falls_back` |
| ai-service ↔ 워커 contract 변경 | **하위 호환** — `ConversationRequest` 새 필드 둘 다 optional. mock-ai-worker / 기존 사이클 페이로드도 그대로 통과. | `ConversationRequest.priorWordResults: ... \| None = None` |
| 페이로드 사이즈 증가 | **wordResults 1 turn 분** (≈1~5KB). Kafka 메시지 평균 size 가 약간 증가하지만 `vllm_max_model_len=8192` 안에 충분히 들어옴. | TOP-K=2, `hint_words[:4]` — prompt 측 ~300byte 추가 |
| Unknown 시그니처 노출 | **silent skip** — `L1Signature(sig_str)` ValueError → `continue`. speech-worker 가 새 시그니처 surface 해도 워커가 죽지 않음. | `test_extract_skips_unknown_signature` |
| Redis 장애 | **silent fallback** — `_store_latest_word_results` 가 예외 흡수 → 다음 turn `priorWordResults=None` → base prompt | `except Exception: logger.exception(...)` |
| mock-ai-worker 경로 | **변경 없음** — mock 도 `wordResults` 키로 발행하므로 캐시 자동 채움. | `_store_latest_word_results` 가 list/empty 가드 |
| 패키지 의존 추가 | **없음** — `bareun-common.taxonomy` 외 새 의존성 없음. `bareun-feedback` (jiwer 종속) 끌고 오지 않음. | `weaknesses.py` 가 라벨/드릴을 flat 테이블로 vendor in |

### 단일 원천 어긋남 리스크

`L1_SIGNATURE_LABELS` 와 `DRILL_HINTS` 는 `BE/speech-worker/app/adapters/labels.py` 및 `AI/packages/feedback/src/bareun_feedback/templates.py` 의 부분 복사. 새 시그니처 추가 시 세 곳 모두 갱신해야 학습자가 보는 한국어 라벨과 LLM prompt 의 영문 라벨이 매치. 강제하는 lint 는 별도 사이클 (`scripts/check_label_sync.py` 추가).

---

## 8. 변경 파일 목록

### BE/core-service (L1-aware 피킹)

| 파일 | 변경 내용 |
|---|---|
| `domain/common/Difficulty.kt` | 신규 — 난이도 enum |
| `domain/conversation/entity/ConversationDataset.kt` | `targetL1`, `difficulty` 칼럼 추가 |
| `domain/conversation/repository/ConversationDatasetRepository.kt` | `findRandomByCategoryAndL1Preference()` 추가 |
| `domain/conversation/service/ConversationService.kt` | userId 파라미터 추가, L1-aware 분기; P3.16 — `preferredDifficulty = user?.placementLevel?.name` 연결 |
| `domain/conversation/controller/ConversationController.kt` | `Authentication?` 파라미터 추가 |
| `db/migration/V4__add_l1_metadata_to_conversation_datasets.sql` | 칼럼/인덱스 추가 |
| `db/migration/V5__backfill_conversation_dataset_l1_metadata.sql` | L1/난이도 자동 백필 |
| `db/migration/V5_dry_run_select.sql` | V5 적용 전/후 결과 검증용 SELECT-only |
| `db/migration/V7__expand_conversation_dataset_l1_metadata.sql` | ZH/JA 확장 백필 + 신규 20개 INSERT |
| `test/.../ConversationServiceTest.kt` | 14개 단위 테스트 (P3.16 — placement 난이도 3건 포함) |

### BE/conversation-worker + BE/ai-service (약점 주입)

| 파일 | 역할 |
|---|---|
| `BE/conversation-worker/app/core/weaknesses.py` | 신규 — `extract_user_weaknesses`, `WeakSignature`, L1 라벨/드릴 힌트 테이블 |
| `BE/conversation-worker/app/core/prompt.py` | `build_system_message(weaknesses=, l1_display=)` 시그니처 확장 + `[학습자 정보]` 블록 |
| `BE/conversation-worker/app/core/pipeline.py` | `_build_messages` 에서 약점 추출 + prompt 빌드 호출 |
| `BE/conversation-worker/app/core/models.py` | `ConversationRequest.priorWordResults` / `l1` optional 필드 추가 |
| `BE/conversation-worker/tests/test_pipeline.py` | 회귀/주입/no-op 케이스 3개 추가 |
| `BE/conversation-worker/tests/test_weaknesses.py` | 신규 — 추출/라벨/메시지 빌더 26개 케이스 |
| `BE/ai-service/app/services/conversation_service.py` | wordResults Redis 캐시 (`_store_latest_word_results`), 조회 (`get_session_word_results`), expire cleanup |
| `BE/ai-service/app/api/routes/conversation_router.py` | `priorWordResults` / `l1` 을 `conversation_request` 페이로드에 부착 |
| `BE/ai-service/tests/test_conversation_weakness_store.py` | 신규 — 저장/조회/cleanup 9개 케이스 |

---

## 9. 다음 사이클 후보

1. **누적 통계 폴백 (옵션 B)** — 세션 캐시 miss 시 `GET /api/v1/users/analytics` 의 `weakL1Signatures` 를 가져와 `priorWordResults` 대신 직접 `WeakSignature[]` 페이로드 전달. 첫 turn 부터 약점 주입.
2. **회화 결과 카드 — Top-3 약점 음소 요약** — FE 측 신규 컴포넌트. 학습자에게 명시적 노출 (ux-flow-audit P1 #6).
3. **L1 라벨 동기화 lint** — `weaknesses.py` / `labels.py` / `templates.py` 의 키 차이를 검증하는 `scripts/check_label_sync.py` 추가.
4. **V9 VI/ZH 재보강** — §6 마이그레이션 이력 참조.
5. **V11 A/B 실험 인프라** — 가중치(현재 3×/1×) 변경 실험 지원.
