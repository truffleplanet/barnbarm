# Conversation L1-Aware Scenario Picker

## 배경

`ConversationService.createSession()` 이 기존에는 `findRandomByCategory(category)` 를 단순 랜덤으로
호출했다. 학습자의 L1(모국어) 정보를 전혀 반영하지 않아 베트남 학습자와 일본 학습자가 동일한 풀에서 동일한
확률로 시나리오를 받는 문제가 있었다.

이 문서는 P3 사이클에서 도입된 L1-aware 가중 랜덤 픽 구현을 설명한다.

---

## 메타데이터 칼럼 명세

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

---

## 가중치 알고리즘

`ConversationDatasetRepository.findRandomByCategoryAndL1Preference()` 가 PostgreSQL native
query 로 실행한다.

### 가중치 표

| 조건 | weight |
|---|---|
| `target_l1` = 요청 L1 **AND** `difficulty` = 요청 난이도 | 4 |
| `target_l1` = 요청 L1 (difficulty 불일치 또는 NULL) | 3 |
| `target_l1` = NULL AND `difficulty` = 요청 난이도 | 2 |
| `target_l1` = NULL AND `difficulty` = NULL (공통 풀) | 1 |
| `target_l1` = 다른 L1 | 0 → **제외** (WHERE 절) |

ORDER BY 절에서 `weight * RANDOM() DESC LIMIT 1` 로 확률적 가중 픽을 구현한다. 가중치가 높은
시나리오가 낮은 시나리오보다 기대값상 우선 선택되지만 매 호출은 여전히 확률적이다.

### cold start 동작

모든 `target_l1 = NULL` 인 상태에서도 알고리즘은 정상 동작한다. WHERE 절 필터링 시
`target_l1 IS NULL OR preferredL1 IS NULL OR target_l1 = preferredL1` 조건으로
null row 는 항상 후보에 포함된다. weight = 1 로 균등 랜덤.

---

## 서비스 호출 흐름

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

P3.16 사이클부터 `preferredDifficulty` 는 `User.placementLevel?.name` 으로 채워진다.
placement 미완료(`placementLevel=null`) 사용자는 기존과 동일하게 null 로 전달된다.

### preferredDifficulty 연결 후 시나리오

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

`nationalCode=null + placementLevel!=null` 조합(국적 미설정이지만 진단 완료 사용자)도
`findRandomByCategoryAndL1Preference(preferredL1=null, preferredDifficulty="BEGINNER")` 로
difficulty 가중치만 적용된다.

---

## 마이그레이션 방식

Flyway 사용 (`spring.flyway.enabled=true`).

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

## 시나리오 큐레이션 가이드 (메타 백필)

신규 시나리오 또는 기존 시나리오에 L1/난이도 메타를 채울 때:

### target_l1 선정 기준

| L1 | 특화 음운 패턴 | 예시 어휘 |
|---|---|---|
| VIETNAM | 종성 ㄹ 탈락, 어두 평음 유성화, 경음 실패, ㅢ 발음 | 달러, 열, 물, 별, 글 포함 문장 |
| JAPAN | 평·경·격 3-way 혼동, ㄹ 측음화, 모음 첨가 | 밥, 법, 밟다; 이중모음 포함 문장 |
| CHINA | 종성 폐쇄음 탈락, ㄹ 권설음화, ㅓ/ㅗ 혼동 | 받침 ㄱ/ㄷ/ㅂ 포함 장문 |

### difficulty 선정 기준

| 레벨 | 문장 특성 |
|---|---|
| BEGINNER | 1–2어절, 빈도 1000위 이내, 음운 변동 없거나 단순 1개 |
| INTERMEDIATE | 3–5어절, 일상 어휘, 음운 변동 1–2개 |
| ADVANCED | 6어절 이상, 전문/격식 어휘, 복합 음운 변동 |

### 백필 SQL 예시

종성 ㄹ이 포함된 기존 시나리오에 VIETNAM 태깅:

```sql
UPDATE conversation_datasets
SET target_l1 = 'VIETNAM'
WHERE question LIKE '%달%'
   OR question LIKE '%열%'
   OR question LIKE '%물%'
   OR question LIKE '%별%'
   OR question LIKE '%글%'
   OR question LIKE '%말%';
```

위 패턴 매칭은 과잉 태깅 위험이 있으므로 큐레이터가 결과를 검토한 후 적용 권장.

---

## V5 자동 백필 (Flyway V5)

### 배경

V4 칼럼 추가 직후 기존 90개 시나리오는 모두 `target_l1 = NULL, difficulty = NULL` 상태여서
L1-aware 픽이 cold-start 폴백으로만 동작했다. Flyway V5 마이그레이션으로 자동 추정 백필을 수행한다.

파일: `BE/core-service/src/main/resources/db/migration/V5__backfill_conversation_dataset_l1_metadata.sql`

### 매칭 규칙

#### target_l1 매칭 원칙

시나리오 `question` 텍스트에 L1-특화 자극어가 **독립 어절**로 포함된 경우에만 태깅한다.
두 개 이상의 L1에 동시 매칭되는 시나리오는 제외(`target_l1 = NULL` 일반 풀 유지).

| L1 | 자극 패턴 | SQL LIKE 조건 | 매칭 근거 |
|---|---|---|---|
| VIETNAM | VI_CODA_LIQUID_LOSS (종성 ㄹ) | `%가는 길을%` | '길' 종성 ㄹ 탈락 연습 |
| VIETNAM | VI_TENSE_CONSONANT_FAILURE (경음) | `%짐을%` | '짐' ㅈ 경음 연습 |
| VIETNAM | VI_CODA_NASAL_MERGER (종성 비음) | `%신고 전화를%`, `%전화로 변경%`, `%전화로 묻는%`, `%의심 전화를%` | '전화' ㄴ→ㅇ 종성 비음 구분 |
| JAPAN | JA_VOWEL_EPENTHESIS (모음 첨가) | `% 책의%`, `% 책을%` | '책' 받침 뒤 모음 첨가 오류 |
| JAPAN | JA_VOWEL_EPENTHESIS (모음 첨가) | `%처방받은 약의%` | '약' 받침 뒤 모음 첨가 오류 |
| CHINA | ZH_LIQUID_RETROFLEX (ㄹ 권설음) | `% 사람에게%`, `% 사람이%` | '사람' 의 ㄹ 권설음화 |
| CHINA | ZH_LIQUID_RETROFLEX (ㄹ 권설음) | `%렌터카%`, `%라켓%` | 어두 ㄹ 권설음화 |
| CHINA | ZH_CODA_NASAL_MERGE_N_NG (ㄴ/ㅇ 혼동) | `% 방이%` | '방' 종성 ㅇ 혼동 |

#### 제외(multi-L1) 목록

| 시나리오 | 충돌 L1 |
|---|---|
| '길에서 사람이 쓰러진' | VI(길) + ZH(사람) |
| '이번 달 책에 대한 감상' | VI(달) + JA(책) + ZH(달) |
| '약을 과다 복용한 사람' | JA(약) + ZH(사람) |

#### difficulty 자동 추정 (글자수 기준)

```sql
BEGINNER     : length(question) <= 42
INTERMEDIATE : 42 < length(question) <= 52
ADVANCED     : length(question) > 52
```

### 예상 백필 결과 (90개 시나리오)

| 메타 | 값 | 개수 |
|---|---|---|
| target_l1 | VIETNAM | 7 |
| target_l1 | JAPAN | 2 |
| target_l1 | CHINA | 5 |
| target_l1 | NULL (일반 풀) | 76 |
| difficulty | BEGINNER | 11 |
| difficulty | INTERMEDIATE | 60 |
| difficulty | ADVANCED | 19 |

일반 풀(target_l1=NULL) 76개로 랜덤 다양성 충분히 유지됨.

### DRY-RUN 검증

마이그레이션 적용 전 검증 쿼리:
`BE/core-service/src/main/resources/db/migration/V5_dry_run_select.sql`

V5 적용 후 분포 확인:

```sql
-- target_l1 × difficulty 매트릭스
SELECT COALESCE(target_l1,'NULL'), COALESCE(difficulty,'NULL'), COUNT(*)
FROM conversation_datasets
GROUP BY target_l1, difficulty
ORDER BY 1, 2;

-- 일반 풀 크기 (권장: 50개 이상)
SELECT COUNT(*) FROM conversation_datasets WHERE target_l1 IS NULL;
```

### 운영자 보정 워크플로우

V5 자동 백필 후 다음 순서로 검토/보정:

1. **검증**: `V5_dry_run_select.sql` SECTION 2~4 실행 → 태깅된 시나리오 목록 확인
2. **검토**: 각 시나리오가 해당 L1 학습자에게 실제 도움이 되는지 음운 맥락 확인
3. **수동 보정**: 오탐/누락 시 직접 UPDATE
   ```sql
   -- 수동 보정 예시
   UPDATE conversation_datasets SET target_l1 = NULL WHERE id = <잘못 태깅된 id>;
   UPDATE conversation_datasets SET target_l1 = 'VIETNAM' WHERE id = <누락된 id>;
   ```
4. **균형 확인**: category × target_l1 매트릭스에서 특정 카테고리에 편중되지 않는지 확인
5. **일반 풀 확인**: `target_l1 IS NULL` 개수가 50개 미만이면 L1 태깅 범위 축소 검토

---

## V7 확장 백필 (Flyway V7)

### 배경

V5 백필 결과 ZH 5건 / JA 2건으로 빈약. `AI/docs/zh-ja-matcher-recall-smoke.md` 에서
ZH/JA cohort 매처 recall smoke (n=50) 결과가 확보되어 TOP 시그니처 기반 추가 큐레이션 수행.

파일: `BE/core-service/src/main/resources/db/migration/V7__expand_conversation_dataset_l1_metadata.sql`

### ZH/JA TOP 매처 시그니처 (smoke 기반)

| L1 | 시그니처 | utt % | 자극 어휘 예시 |
|---|---|---:|---|
| ZH | ZH_LARYNGEAL_3WAY_CONFUSION | 36% | 가격, 교통, 카드, 고장 (평·격음 페어) |
| ZH | ZH_LIQUID_RETROFLEX | 26% | 렌트, 레스토랑, 자료, 리뷰 (어두/어중 ㄹ) |
| ZH | ZH_FINAL_STOP_RELEASE | 24% | 직접, 적금, 연락 (종성 ㄱ 미파) |
| ZH | ZH_CODA_NASAL_MERGE_N_NG | 10% | 영수증, 송금, 공연, 강의 (종성 ㄴ/ㅇ) |
| JA | JA_LARYNGEAL_3WAY_CONFUSION | 26% | 가방, 가격, 가장, 가까운 (평·경·격 3-way) |
| JA | JA_LIQUID_LATERAL | 24% | 복용, 열차, 번호 (ら행 ↔ ㄹ lateral) |
| JA | JA_VOWEL_EO_O_MERGER | 20% | 보증금, 소득, 공제 (ㅓ↔ㅗ) |
| JA | JA_GLIDE_DROP | 18% | 야외, 요가 (ㅑ/ㅛ 활음 탈락) |
| JA | JA_CODA_NASAL_TO_N | 18% | 발표, 연습, 근방, 공간 (종성 ㅇ→ㄴ) |

### V7 매칭 규칙 (추가 백필 — Part 1)

| L1 | 자극 패턴 | SQL LIKE 조건 | 매칭 근거 |
|---|---|---|---|
| CHINA | ZH_LARYNGEAL_3WAY | `%과일 가격을%` | '가격' 가·까·카 3-way |
| CHINA | ZH_CODA_NASAL_MERGE | `%영수증을%` | '영수증' 종성 ㅇ 혼동 |
| CHINA | ZH_LARYNGEAL_3WAY | `%차량 고장으로%` | '고장' 평·격음 페어 |
| CHINA | ZH_CODA_NASAL_MERGE | `%해외 송금%` | '송금' 종성 ㅇ 혼동 |
| CHINA | ZH_FINAL_STOP_RELEASE | `%적금 상품%` | '적금' 종성 ㄱ 미파 |
| JAPAN | JA_SIBILANT_TENSE | `%사이즈를%` | '사이즈' ㅅ/ㅆ 구분 |
| JAPAN | JA_CODA_NASAL_TO_N | `%잔액이 부족하다는%` | '충전' 종성 ㅇ→ㄴ |
| JAPAN | JA_GLIDE_DROP | `%요리 학원에서%` | '요리' ㅛ 활음 탈락 |
| JAPAN | JA_LIQUID_LATERAL | `%기타 레슨%` | '레슨' ら행 ↔ ㄹ |
| JAPAN | JA_CODA_NASAL_TO_N | `%결석 사유를%` | '보충' 종성 ㅇ→ㄴ |

#### V7 제외(multi-L1) 목록

V5 제외 목록 유지 + 추가:

| 시나리오 | 충돌 L1 |
|---|---|
| '길에서 사람이 쓰러진' | VI(길) + ZH(사람) |
| '이번 달 책에 대한 감상' | VI(달) + JA(책) |
| '약을 과다 복용한 사람' | JA(약) + ZH(사람) |
| '학교 도서관에서 특정 자료 대출' | JA(학교) + ZH(자료) |
| '소화제를 추천해달라고' | JA(ㅅ/ㅆ 소) + ZH(소/사 권설음 ambig.) → NULL 유지 |

### V7 신규 INSERT 가이드 (Part 2)

신규 시나리오 작성 시 아래 단어 풀과 카테고리 매핑을 참고한다.

#### ZH 자극 단어 풀

| 시그니처 | 단어 예시 | 카테고리 맥락 |
|---|---|---|
| ZH_LARYNGEAL_3WAY | 가격, 카드, 카페, 교통, 고장, 계산 | SHOPPING, DIRECTIONS, EMERGENCY |
| ZH_LIQUID_RETROFLEX | 렌트, 레스토랑, 자료, 리뷰, 반납 | TRANSPORTATION, ACCOMMODATION, WORK_AND_SCHOOL |
| ZH_FINAL_STOP_RELEASE | 직접, 적금, 연락, 확인 | MEDICAL, BANKING |
| ZH_CODA_NASAL_MERGE_N_NG | 영수증, 송금, 공연, 강의, 공유 | SHOPPING, BANKING, LEISURE, WORK_AND_SCHOOL |

#### JA 자극 단어 풀

| 시그니처 | 단어 예시 | 카테고리 맥락 |
|---|---|---|
| JA_LARYNGEAL_3WAY | 가방, 가격, 가장, 가까운, 깎아 | SHOPPING, DIRECTIONS |
| JA_LIQUID_LATERAL | 복용, 열차, 번호, 레슨 | MEDICAL, TRANSPORTATION |
| JA_VOWEL_EO_O_MERGER | 보증금, 소득, 공제, 처리 | ACCOMMODATION, BANKING |
| JA_GLIDE_DROP | 야외, 요가, 요리, 야구 | EMERGENCY, LEISURE |
| JA_CODA_NASAL_TO_N | 발표, 연습, 근방, 공간, 공연 | WORK_AND_SCHOOL, DIRECTIONS |

#### 신규 시나리오 작성 규칙

1. 형식: `당신은 [상황]. 어떻게 [답변/질문]해야 할까요?`
2. 자극어 1~2개 자연스럽게 포함 (카테고리 맥락 유지)
3. 길이 43~52자 권장 (INTERMEDIATE 기준). BEGINNER(≤42) / ADVANCED(>52) 소수 허용
4. multi-L1 충돌 단어 없이 단일 L1만 자극
5. 이미 기존 90개 + V7 백필에서 같은 자극어를 쓴 경우 다른 단어 선택

### V7 예상 결과

| | V5 이후 | V7 이후 | 변화 |
|---|---:|---:|---:|
| CHINA | 5 | 20 | +15 |
| JAPAN | 2 | 17 | +15 |
| VIETNAM | 7 | 7 | 0 |
| NULL (일반 풀) | 76 | 66 | -10 |
| 총 시나리오 | 90 | 110 | +20 |

일반 풀(NULL) 66개 — 권장 최소(50개) 유지.

difficulty 분포 (V7 후, 110개):
- BEGINNER 11 / INTERMEDIATE 67 / ADVANCED 32

### V7 DRY-RUN 검증

V7 적용 후 인라인 주석 쿼리(V7 SQL 파일 하단 `/* DRY-RUN */` 섹션) 실행:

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

### 향후 V9, V11 운영자 보강 패턴

V7 이후 사이클에서 다음 순서로 보강 권장:

1. **V9 — VI 재보강**: VI 매처 미점화 4개(`VI_DIPHTHONG_UI_FAILURE`, `VI_NORTHERN_R_FRICATIVE` 등)
   자극어 추가. 특히 `ㅢ` 포함 시나리오가 현재 0개이므로 LEISURE/SHOPPING에 1~2개 신규 추가.

2. **V9 — ZH 표본 확대 매처 재평가**: `ZH_CODA_NASAL_CONFUSION` (n=50 미점화)
   n=200 smoke 확장 후 충분히 점화되면 SQL 패턴 추가.

3. **V11 — A/B 분기 준비**: `target_l1 = 'CHINA' OR target_l1 IS NULL` 두 버전
   가중치(현재 3×/1×)를 변경하는 A/B 실험 인프라 구축 시 이 문서 §가중치 표 업데이트.

4. **운영 UI 큐레이션 워크플로우**:
   - 새 시나리오 추가: INSERT + target_l1 + difficulty 수동 지정
   - 잘못 태깅된 시나리오: `UPDATE SET target_l1 = NULL WHERE id = ?`
   - L1별 균형 주기 점검: 각 L1 최소 15개 유지 권장

---

## 변경 파일

| 파일 | 변경 내용 |
|---|---|
| `domain/common/Difficulty.kt` | 신규 — 난이도 enum |
| `domain/conversation/entity/ConversationDataset.kt` | `targetL1`, `difficulty` 칼럼 추가 |
| `domain/conversation/repository/ConversationDatasetRepository.kt` | `findRandomByCategoryAndL1Preference()` 추가 |
| `domain/conversation/service/ConversationService.kt` | userId 파라미터 추가, L1-aware 분기; P3.16 — `preferredDifficulty = user?.placementLevel?.name` 연결 |
| `domain/conversation/controller/ConversationController.kt` | `Authentication?` 파라미터 추가 |
| `db/migration/V4__add_l1_metadata_to_conversation_datasets.sql` | 칼럼/인덱스 추가 Flyway 스크립트 |
| `db/migration/V5__backfill_conversation_dataset_l1_metadata.sql` | L1/난이도 자동 백필 Flyway 스크립트 |
| `db/migration/V5_dry_run_select.sql` | V5 적용 전/후 결과 검증용 SELECT-only 쿼리 |
| `db/migration/V7__expand_conversation_dataset_l1_metadata.sql` | ZH/JA 확장 백필 + 신규 20개 INSERT |
| `test/.../ConversationServiceTest.kt` | 14개 단위 테스트 (P3.16 — placement 난이도 3건 추가) |
