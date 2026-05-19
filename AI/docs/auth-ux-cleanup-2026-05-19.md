# 인증 UX 정리 (Track P) — 2026-05-19

> 비로그인 / 토큰 만료 시 학습자에게 부적절한 메시지가 노출되던 문제를 정리.
> 정책 자체는 유지하고 (보호된 API 는 그대로 인증 필수), 사용자 노출 텍스트와
> 분기 흐름만 정비했다.

## 문제 정의

### 사용자 QA (원문)

> "지금 유저한테 로그인 안하고 뭐 하면 '리프레시 토큰이 만료되었습니다' 이런식으로
> 메시지가 뜨는데 유저플로우상 부적절. 이런 사항들 더 있는지 확인 및 적절한
> 방향으로 수정"

### 발견된 부적절 노출

| # | 위치 | 노출 메시지 | 사용자 컨텍스트 | 문제 |
|---|------|-------------|----------------|------|
| 1 | `lib/api/client.ts` refresh 분기 | `"리프레시 토큰이 없습니다."` | 한 번도 로그인 안 한 사용자 | 토큰 개념은 사용자에게 무의미 |
| 2 | BE `UNAUTHORIZED` (gateway) | `"인증이 필요합니다."` | 401 노출 | 비교적 OK 이지만 dialog 자동 노출이 더 적절 |
| 3 | BE `INVALID_TOKEN` | `"유효하지 않은 토큰입니다."` | refresh 실패 | "토큰" 이라는 단어 노출 |
| 4 | 페이지 단 inline error banner | BE message 그대로 표시 | speech / bookmarks / placement / types / mypage / conversation | 글로벌 dialog 와 중복 노출, raw 메시지가 사용자에게 노출 |
| 5 | 토큰 만료 후 silently 로그아웃 부재 | (UX 결손) | refresh 실패 후 다음 클릭까지 stale 상태 유지 | 사용자가 "왜 안 되는지" 알 수 없음 |
| 6 | LoginDialog 자동 호출 없음 | (UX 결손) | 보호된 API 호출 → 에러만 표시, dialog 안 뜸 | 다음 액션 가이드 부재 |

전수 점검 키워드: `리프레시`, `만료`, `UNAUTHORIZED`, `401`, `403`, `FORBIDDEN`, `INVALID_TOKEN`.

## 채택 정책

> 정책 자체는 그대로 유지. BE 의 whitelist 가 `/auth/signup` + `/auth/login` 뿐이므로
> 학습 페이지 (`/speech`, `/conversation`, `/types`, `/onboarding/placement`,
> `/mypage`, `/speech/bookmarks`) 는 모두 인증 필수. 본 작업은 그 정책에서
> 학습자에게 노출되는 텍스트 / 흐름 갭만 좁힌다.

### A. 인증 에러 분기 명확화 (`lib/api/client.ts`)

1. **`AUTH_REQUIRED`** — `auth: true` 호출 + access token 부재.
   - BE 에 보내지 않고 client 에서 즉시 throw.
   - 메시지: `"로그인이 필요한 기능이에요."`
   - 글로벌 `auth-required` 이벤트 dispatch (reason: `missing`).

2. **`SESSION_EXPIRED`** — refresh 실패 또는 refresh 후에도 401.
   - `clearAuthTokens()` + 글로벌 `auth-required` 이벤트 (reason: `expired`).
   - 메시지: `"세션이 만료됐어요. 다시 로그인해 주세요."`

3. `isAuthRequiredError(error)` helper export — 페이지 컴포넌트가 inline error
   배너 노출을 스킵하는 데 사용.

### B. 글로벌 LoginDialog (`components/shared/header.tsx`)

- `AUTH_REQUIRED_EVENT` 글로벌 listener 등록.
- reason 별 toast 분기:
  - `missing` → `showWarningToast("로그인이 필요한 기능이에요.", ...)`
  - `expired` → `showWarningToast("세션이 만료됐어요.", "다시 로그인해 주세요.")`
- 3초 throttle — 한 페이지가 동시에 여러 보호된 API 를 호출하면 toast 가 1번만.
- 로그인/회원가입 페이지에서는 listener skip (불필요).
- toast 후 `setIsLoginOpen(true)` 로 LoginDialog 자동 노출.

### C. 페이지 단 silent fail

각 페이지에서 `catch (error)` 블록 첫 줄에 `isAuthRequiredError(error)` 체크를
추가, 인증 에러는 inline banner / toast 노출하지 않고 그냥 return. 글로벌
listener 가 이미 toast + dialog 처리하므로 중복 노출 방지.

대상:
- `features/speech/components/speech-page-client.tsx` (search/analyze/evaluate)
- `features/speech/components/speech-bookmark-page-client.tsx` (load/delete)
- `features/speech/components/speech-pronunciation-result-detail-dialog.tsx` (북마크 저장)
- `features/conversation/components/conversation-page-client.tsx` (시나리오/next/analyze)
- `features/placement/components/placement-page-client.tsx` (분석)
- `features/types/components/types-page-client.tsx` (practice/evaluate)
- `features/user-analytics/components/analytics-page-client.tsx` (analytics)

### D. 학습자 flow 점검 결과

| 페이지 | 현재 정책 | 비로그인 진입 시 동작 |
|--------|----------|---------------------|
| `/speech` 검색 | 인증 필수 (BE whitelist 외) | LoginDialog 자동 open + toast |
| `/conversation` | 인증 필수 | LoginDialog 자동 open + toast |
| `/types` | 인증 필수 (practice 호출 시) | LoginDialog 자동 open + toast |
| `/onboarding/placement` | 인증 필수 | `auth-required` 페이지 분기 (기존) |
| `/mypage` (analytics) | 인증 필수 | UnauthedHero 노출 (기존) |
| `/speech/bookmarks` | 인증 필수 | UnauthedHero 노출 (이번 추가) |

## 변경 파일

### 핵심 변경

- `FE/bareunbaleum/lib/auth/token-store.ts` — `AUTH_REQUIRED_EVENT` + `dispatchAuthRequired()` 추가
- `FE/bareunbaleum/lib/api/client.ts` — 비로그인 pre-check, refresh 실패 정규화, 401 재시도 후 실패 정규화, `isAuthRequiredError()` export
- `FE/bareunbaleum/components/shared/header.tsx` — `AUTH_REQUIRED_EVENT` listener + 자동 dialog/toast

### 페이지 단 정리

- `FE/bareunbaleum/features/speech/components/speech-page-client.tsx`
- `FE/bareunbaleum/features/speech/components/speech-bookmark-page-client.tsx` (+ UnauthedHero)
- `FE/bareunbaleum/features/speech/components/speech-pronunciation-result-detail-dialog.tsx`
- `FE/bareunbaleum/features/conversation/components/conversation-page-client.tsx`
- `FE/bareunbaleum/features/placement/components/placement-page-client.tsx`
- `FE/bareunbaleum/features/types/components/types-page-client.tsx`
- `FE/bareunbaleum/features/user-analytics/components/analytics-page-client.tsx`

## 회귀

- `npx tsc --noEmit` — 0 errors
- 페이지별 시각 검증 (비로그인 진입 → dialog 자동 노출 / mypage·bookmarks hero 노출)

## 알려진 한계 & 후속 권장

1. **`auth: true` 가 기본값이라 추가 보호 API 가 늘면 자동으로 가드 적용됨.** 별도 작업 불필요.
2. **`auth: false` 로 명시한 호출 (`login`, `signup`)** 은 정상적으로 동작 — pre-check 우회.
3. **BE 가 `403 FORBIDDEN`을 학습자에게 직접 노출하는 케이스는 발견되지 않음** — 권한 부족 상황은 현재 학습 페이지에 존재하지 않음.
4. 후속 권장:
   - LoginDialog 닫기 시 "직전 액션 cancel" 메커니즘은 현재 미구현 — 사용자가 dialog 닫으면 그냥 닫힌 상태로 유지. 필요하면 추후 보강.
   - `/?login=1` URL 기반 dialog open 은 유지, 추가 query param (`?login=1&return=/speech?q=...`) 으로 로그인 후 자동 복귀를 구현하면 더 부드러움. 별도 PR 추천.
