# P2.9 — 학습 분석 마이페이지 스펙

이 문서는 BE `core-service` 가 노출하는 `/api/v1/users/analytics` GET 의 응답
구조와, 집계에 사용된 SQL 의도, 라벨 매핑 동기화 방식을 정리한다. 게임 메커닉
(포인트·뱃지 등)은 의도적으로 제외하며, "학습 진도 + 약점 분석 + 추천 액션"
세 축만 다룬다.

## 1. 엔드포인트

| Method | Path | Auth |
|---|---|---|
| GET | `/api/v1/users/analytics` | JWT 필수 |

작업 문서에서는 `/api/me/analytics` 로 기재됐지만, 기존 코드베이스의 컨벤션
(`/api/v1/users/...`) 을 따른다. API Gateway 의 `userRoutes` 가 이미
`/api/v1/users/**` 를 core-service 로 라우팅하므로 별도 게이트웨이 라우트
추가는 필요 없다.

## 2. 응답 스키마

`UserAnalyticsResponse` (Kotlin DTO 위치: `BE/core-service/src/main/kotlin/com/barnbarm/coreservice/domain/user/dto/response/UserAnalyticsResponse.kt`)

| 필드 | 타입 | 의미 |
|---|---|---|
| `totalPractices` | Long | `user_practices` row count (모든 발음 시도) |
| `totalBookmarks` | Long | 피드백이 1개 이상인 distinct practice 수 |
| `attendanceStreak` | Int | `users.attendance_streak` |
| `nickname` | String | 인사말 노출용 |
| `weakPhonologicalProcesses` | `WeakProcessItem[]` (max 5) | `user_practice_feedbacks.pronunciation_type` 별 등장 횟수 TOP 5 |
| `weakL1Signatures` | `WeakSignatureItem[]` (max 5) | `feedback_json.phonemeResults[]` 의 `l1Signature` (틀린 phoneme 만) 별 등장 횟수 TOP 5 |
| `recentActivity` | `DailyActivityItem[]` (length=7) | 최근 7일 일별 발음 시도 수, 활동 없는 날은 0 (서비스 layer fill-in) |
| `accuracyTrend` | `AccuracyTrend?` | 최근 7일 / 30일 평균 정확도. 데이터 부족 시 객체 자체가 null |

서버 응답은 `ResponseWrappingAdvice` 가 자동으로
`{ isSuccess, code, message, result: UserAnalyticsResponse }` 형태로 감싼다.

## 3. 핵심 SQL

| 집계 | 방식 |
|---|---|
| `totalPractices` | `SELECT COUNT(*) FROM user_practices WHERE user_id = ?` |
| `totalBookmarks` | `SELECT COUNT(DISTINCT p.id) FROM user_practices p JOIN user_practice_feedbacks f ON f.practice_id = p.id WHERE p.user_id = ?` |
| `weakPhonologicalProcesses` | `pronunciation_type` 별 `GROUP BY` + `ORDER BY count DESC` + LIMIT 5 |
| `weakL1Signatures` | `jsonb_array_elements(feedback_json -> 'phonemeResults')` 펼친 뒤 `->>'l1Signature'` 추출. `isCorrect=false` 만 카운트 |
| `recentActivity` | `DATE(created_at)` 별 `GROUP BY`. 7일 미만 row 는 service 가 0 으로 채움 |
| `accuracyTrend` | phoneme array 펼친 뒤 `SUM(isCorrect) / COUNT(*)`. 데이터 0건이면 null |

N+1 / 다중 round-trip 회피를 위해 단일 endpoint 에서 6개 read-only 쿼리를
독립적으로 실행한다 (모든 쿼리가 user_id 인덱스 단일 컬럼 필터). JSONB 함수
호출이 있어 row 수가 많으면 비용이 증가할 수 있으므로, 추후 W2 정규화 테이블
(`user_practice_phonemes`) 도입 시 JSONB → 컬럼 인덱스 기반으로 옮길 것.

## 4. 라벨 매핑 동기화

L1 시그니처 → 한국어 라벨은 두 소스가 같이 관리된다:

| 위치 | 형태 |
|---|---|
| `BE/speech-worker/app/adapters/labels.py` | Python `dict[L1Signature, str]` |
| `BE/core-service/src/main/kotlin/com/barnbarm/coreservice/domain/user/util/L1SignatureLabels.kt` | Kotlin `Map<String, String>` |

새 L1 signature 가 추가될 때 두 파일을 동시에 업데이트한다. 알 수 없는
signature 가 응답에 노출될 때는 BE 가 키 (`VI_CODA_LIQUID_LOSS` 처럼) 를
그대로 라벨로 돌려보내 FE 는 항상 한국어 문자열을 보장한다.

W2 정규화 테이블이 들어오고 통계가 BE 단독으로 가능해지면 라벨도 BE 단일
관리로 좁힐 수 있다.

## 5. FE 통합

- 라우트: `/mypage` (`FE/bareunbaleum/app/mypage/page.tsx`)
- API: `getUserAnalytics()` — `FE/bareunbaleum/features/user-analytics/api/get-analytics.ts`
- 추천 카드: `RecommendationPanel` 에 `tagFilter` prop 추가. 사용자의
  약점 음운 변화 TOP 1-2 를 `tag` 로 변환해 매칭되는 문장만 노출.

## 6. 향후 확장 (P2.11+)

- "다시 풀기" 통계 — P2.11 에서 user_practice 에 retry-of 컬럼 도입되면
  본 응답에 `retryCount`, `retrySuccessRate` 추가.
- AB 테스트 데이터 — 동일 문장의 시도 간 정확도 변화를 phoneme array 단위로
  추적해 학습 효과 메트릭 노출.
- 학습자 cohort 비교 — L1 별 (VI/ZH/JA) 평균 정확도 percentile 을 응답에
  포함해 "같은 모국어 학습자 대비" 카드 노출.
- 차트 시각화 — 현재는 div/span bar 로 단순 표시. recharts 도입 시
  weekly histogram / signature radar 등으로 확장.
- W2 정규화 — `user_practice_phonemes` 테이블이 들어오면 JSONB 함수 호출
  제거 + 인덱스 기반 집계로 비용 축소.
