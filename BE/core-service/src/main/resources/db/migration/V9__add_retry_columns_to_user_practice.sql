-- P2.11 retry-aware 칼럼 보강 (2026-05-20)
--
-- UserPractice 엔티티(.../domain/user/entity/UserPractice.kt)에 retry 기능용
-- 칼럼 3개가 추가됐으나 대응 Flyway 마이그레이션이 누락돼 있었다. 같은 시기에
-- 들어온 ab_bucket 은 V8 을 받았지만 retry 칼럼은 빠졌다.
--
-- ddl-auto=none(application-{dev,local}.yaml) 환경에서 Flyway 가 스키마를
-- 전적으로 소유하므로, 이 칼럼들이 DB 에 없으면 user_practices 를 읽는 모든
-- 쿼리가 "column ... does not exist" 로 실패한다. 결과적으로 오답노트 관련
-- 엔드포인트 전부 — GET/POST/PATCH/DELETE /api/v1/speech/bookmarks — 가 500.
--
-- 엔티티 매핑:
--   previous_user_pronunciation : 직전 시도 발음 백업 (nullable)
--   attempt_count               : 누적 시도 횟수, 최초 저장 = 1 (NOT NULL)
--   last_attempted_at           : 마지막 retry 시각 (nullable)
--
-- 기존 행은 attempt_count = 1 로 백필(DEFAULT 1). previous_user_pronunciation /
-- last_attempted_at 는 NULL — BookmarkResponse 의 기본값(attemptCount=1,
-- 나머지 null)과 정확히 일치하므로 레거시 북마크도 그대로 직렬화된다.
-- IF NOT EXISTS: ddl-auto=none 라 정상 환경엔 칼럼이 없지만, 로컬에서 수동
-- ALTER 로 임시 우회한 DB 가 있을 수 있어 멱등하게 둔다(추가 동작뿐).
ALTER TABLE user_practices
    ADD COLUMN IF NOT EXISTS previous_user_pronunciation VARCHAR   NULL,
    ADD COLUMN IF NOT EXISTS attempt_count               INTEGER   NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS last_attempted_at           TIMESTAMP NULL;
