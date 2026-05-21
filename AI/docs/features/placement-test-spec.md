# Placement Test — 사양 (P3.15)

> 첫 진입 학습자가 5~7 문장을 읽으면 시스템이 학습자 레벨과 약점을 측정해 맞춤 진입점을 제공한다.

## 1. 목표

- **첫 진입 사용자 onboarding**: 학습자의 현재 발음 능력 + L1 영향 약점을 한 번에 측정.
- **개인화된 진입점**: 측정 결과에 따라 회화/발음 추천 + 적절한 시작 카테고리.
- **재진단 가능**: 마이페이지에서 언제든지 다시 받을 수 있다(같은 엔드포인트 호출).

## 2. 5~7 문장 선정 근거

선정 기준:
1. **난이도 점진성** — BEGINNER → INTERMEDIATE → ADVANCED 가 자연스럽게 섞임.
2. **L1 자극 분산** — VI 종성 ㄹ, JA 받침 모음 첨가, ZH 평·경·격 등 핵심 L1 시그니처를 자극.
3. **음운 다양성** — 격음·경음·평음, 비음화, 연음, 한자어 발음 등을 골고루 포함.
4. **길이 분포** — 짧음(5음절 이하) ~ 장문(20+음절) 까지.
5. **친숙도** — 일상에서 자주 쓰는 표현 위주.

### 최종 7문장 (`FE/bareunbaleum/features/placement/data/sentences.ts`)

| id          | 한국어                                                       | difficulty   | targetL1 | 자극 음운       |
|-------------|---------------------------------------------------------------|--------------|----------|------------------|
| p-beg-01    | 안녕하세요.                                                   | BEGINNER     | null     | 기본 인사 / 받침 ㄴ·ㅇ |
| p-beg-02    | 물 한 잔 주세요.                                              | BEGINNER     | null     | 종성 ㄴ·ㄹ / 평음 |
| p-beg-03-l1 | 내일 일찍 일어날 거예요.                                      | BEGINNER     | VI       | 종성 ㄹ 3회 — VI 진단 |
| p-int-01    | 오늘 날씨가 정말 좋네요.                                      | INTERMEDIATE | null     | 비음화 + 연음    |
| p-int-02    | 이번 주말에 친구들과 영화를 보러 갈 거예요.                   | INTERMEDIATE | JA       | 받침 다수 — JA 모음 첨가 자극 |
| p-adv-01    | 환불 절차에 대해 자세히 안내드리겠습니다.                     | ADVANCED     | ZH       | 한자어 격음/경음 — ZH 평·경·격 |
| p-adv-02    | 이번 회의 결과를 정리해서 모든 부서에 공유해 주세요.          | ADVANCED     | null     | 장문 + 한자어    |

> 향후 ZH/JA L2 manifest 통합 시 학습자 L1 별 변형 세트 분기 가능. 현재는 모두 동일 7문장.

## 3. Level 산출 알고리즘

입력: 모든 attempt 의 `wordResults` 를 평탄화한 단어 리스트.

```
correctRatio = words.count { isCorrect } / words.size

if correctRatio >= 0.85  → ADVANCED
if correctRatio >= 0.60  → INTERMEDIATE
else                     → BEGINNER
```

경계 정책: `>=` 동률 시 더 높은 레벨로 올린다(학습자를 칭찬해 주는 방향).

빈 입력은 BEGINNER 로 fallback 하지만, validate 단계에서 빈 wordResults 는 `INVALID_INPUT` 으로 차단되므로 정상 경로에서는 도달하지 않는다.

### 임계값 선정 사유

- **0.85**: 위 7문장 평균 단어 수 ≈ 10 이라고 가정하면 70단어 중 60+ 정답 필요. 명백히 잘하는 학습자만 ADVANCED.
- **0.60**: 70단어 중 42+ 정답 — 일상 발음은 통하는 수준.
- **그 외**: BEGINNER. 기본기 다지기부터.

## 4. Weak Signature TOP 3 산출

입력: 모든 phoneme 결과 중 `isCorrect=false` + `l1Signature` 가 있는 항목.

```
counts = phonemes
    .filter { not isCorrect AND l1Signature not null AND non-blank }
    .groupBy { l1Signature }
    .count()

top3 = counts.entries
    .sortBy { count DESC, l1Signature ASC }   // 동률 시 알파벳 순(결정적)
    .take(3)
```

각 항목은 `L1SignatureLabels.resolve()` 로 한국어 라벨 lookup. 알 수 없는 키는 키 그대로 노출.

특이 케이스:
- 약점이 전혀 없으면 빈 리스트(UI 가 "특별히 약한 패턴 없음" 안내).
- 약점이 1~2개뿐이어도 그대로 노출(빈도 1회짜리도 포함).

## 5. 추천 카테고리 매핑

| Level | Category (label) | enum                | 사유 |
|-------|------------------|---------------------|------|
| BEGINNER     | 소비       | SHOPPING            | 가장 자주 쓰는 일상 상호작용. 짧은 발화 |
| INTERMEDIATE | 교통       | TRANSPORTATION      | 길/방향 표현. 중간 길이의 격식 어휘   |
| ADVANCED     | 직장/학교 | WORK_AND_SCHOOL     | 한자어/복문 비중 높음                 |

향후 확장 시 weak signature → category 도 매핑할 수 있다(현재는 level 단일 축).

## 6. 데이터 모델

### User 칼럼 (V6 마이그레이션)

```sql
ALTER TABLE users
    ADD COLUMN placement_completed         BOOLEAN   NOT NULL DEFAULT FALSE,
    ADD COLUMN placement_level             VARCHAR   NULL,
    ADD COLUMN placement_weak_signatures   JSONB     NULL,
    ADD COLUMN placement_completed_at      TIMESTAMP NULL;
```

- 기존 row 는 `placement_completed=false` 로 채워져 모든 학습자가 진단을 받을 수 있게 됨.
- 재진단 시 같은 row 가 덮어쓰기됨(history 보존 안 함 — 향후 별도 테이블로 분리 가능).

### API

| Method | Path                            | 기능 |
|--------|---------------------------------|------|
| POST   | `/api/v1/users/placement`       | 결과 제출 + 산출 결과 반환 |
| GET    | `/api/v1/users/placement`       | 현재 상태 조회 (placementCompleted + 결과) |

## 7. FE 플로우

```
/onboarding/placement
  loading (GET 상태)
    ├─ placement_completed=true  → 결과 화면 즉시
    └─ false                      → intro
  intro
    └─ "진단 시작" → step 0
  step n (n = 0..totalSteps-1)
    ├─ 표준 발음 청취 (TTS)
    ├─ 녹음
    ├─ 분석 (POST /speech/records → polling)
    ├─ wordResults 누적
    └─ n+1 == totalSteps → submitting → result
  result
    └─ 레벨 / 약점 TOP3 / 추천 카테고리 / CTA
```

## 8. 자동 redirect (구현됨 — P3.16 사이클)

### 구현 방식

강제 page push 대신 **onboarding 유도 dialog** 방식으로 구현 (거부감 완화).

1. **트리거 시점**:
   - `Header` 컴포넌트의 `syncProfile` effect 가 실행될 때 — 로그인 직후 및 route 변경마다.
   - `loadProfile()` 응답에서 `placementCompleted=false` 이고 skip cooldown 이 만료됐으면 dialog 표시.

2. **위치**: `components/shared/header.tsx`
   - 모든 페이지의 Header 에 통합. 별도 Provider/레이아웃 wrapping 불필요.
   - `/onboarding/**` 경로에서는 dialog 억제 (진단 페이지에 이미 있으니).

3. **스킵 정책**:
   - "나중에 할게요" 클릭 시 `localStorage.placement_skipped_at` 에 타임스탬프 기록.
   - 7일 이내 재방문에서는 dialog 생략 (`PLACEMENT_SKIP_TTL_MS = 7d`).
   - "지금 진단 받기" 클릭 → `/onboarding/placement` 로 `router.push`.

4. **BE — `/me` 응답에 `placementCompleted` 추가**:
   - `UserInfoResponse` 에 `placementCompleted: Boolean`, `nationalCode: String?` 추가.
   - `UserService.getMyInfo`, `updateMyInfo` 에서 User 엔티티로부터 채워 반환.
   - `MyInfoResult` (FE 타입) 에 `placementCompleted?: boolean` 추가.
   - `CachedProfile` 에 `placementCompleted: boolean` 추가 — 레거시 응답(필드 누락) 시 `true` 로 간주해 기존 사용자 방해 방지.

5. **마이그레이션**:
   - 기존 사용자에게도 적용. `placement_completed=false` 기본값으로 모두 권유됨.
   - 7일 cooldown 으로 반복 노출 제한.

## 9. 향후 확장

1. **재진단 history**: `user_placement_attempts` 테이블 신설. 진단 결과 변동(레벨 상승/하락) 추적.
2. **A/B 비교**: 진단 후 N일 학습 → 재진단으로 약점 개선 효과 측정.
3. **L1 별 변형 세트**: VI/JA/ZH 학습자에게 각 L1 특화 자극 문장을 추가로 보여 줌.
4. **weak signature → category 매핑**: level 1축에서 weak ✕ level 2축으로 추천 정교화.
5. **scoring posterior 활용**: `isCorrect` 단순 boolean 대신 posterior 가중치를 적용한 level 산출.

## 10. 테스트

### BE

- `PlacementServiceTest` (23 tests):
  - `computeLevel`: 임계값 경계, 빈 입력, 100%/0%
  - `computeWeakSignatures`: 빈도/알파벳 동률, unknown signature, isCorrect=true 무시
  - `recommendCategory`: 3 레벨 매핑
  - `submit`: 정상, 약점 없음, 검증 실패(< MIN, > MAX, 중복 id, 빈 wordResults), USER_NOT_FOUND
  - `getStatus`: 미완료, 완료, USER_NOT_FOUND

### FE

- typecheck (`npx tsc --noEmit`) 통과.
- 통합 테스트(playwright 등)는 후속 사이클.
