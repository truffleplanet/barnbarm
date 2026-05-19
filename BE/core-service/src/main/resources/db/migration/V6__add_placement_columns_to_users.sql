-- P3.15 Placement test — 신규 학습자가 5~7 문장을 읽으면 시스템이 레벨/약점을
-- 산출해 맞춤 진입점을 제공한다. 결과는 User row에 직접 저장한다(1:1 관계).
--
-- 칼럼 spec:
--   placement_completed       : 진단 완료 여부. nullable 금지 (기본 false). FE가
--                                초기 진입 시 자동 redirect 여부를 판단하는 single
--                                source of truth.
--   placement_level            : 산출된 레벨 enum (Difficulty: BEGINNER/INTERMEDIATE
--                                /ADVANCED). 미완료 사용자는 null.
--   placement_weak_signatures  : TOP 3 약점 L1 signature 키 배열 (jsonb).
--                                FE가 추천 카테고리 + 마이페이지 카드에서 활용.
--                                미완료 또는 약점 없음(전부 정답) 시 null.
--   placement_completed_at     : 진단 완료 시각. 재진단 정책 도입 시 cooldown용.
--
-- 기존 row 전부 placement_completed=false 로 채워지므로 마이그레이션 후 모든 학습자가
-- placement 화면으로 안내된다(스킵 정책은 FE에서 처리).
ALTER TABLE users
    ADD COLUMN placement_completed         BOOLEAN   NOT NULL DEFAULT FALSE,
    ADD COLUMN placement_level             VARCHAR   NULL,
    ADD COLUMN placement_weak_signatures   JSONB     NULL,
    ADD COLUMN placement_completed_at      TIMESTAMP NULL;
