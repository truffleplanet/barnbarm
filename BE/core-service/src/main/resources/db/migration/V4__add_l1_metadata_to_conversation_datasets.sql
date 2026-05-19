-- P3 L1-aware 시나리오 픽 — ConversationDataset에 L1/난이도 메타데이터 칼럼 추가.
--
-- 두 칼럼 모두 nullable + default null:
--   target_l1  : NULL = 모든 학습자 공통 풀. 값이 있으면 해당 L1 학습자 우선 가중.
--   difficulty : NULL = 난이도 미지정(일반 풀). 향후 사용자 숙련도와 매칭 예정.
--
-- 기존 row는 null로 유지되어 일반 풀로 동작하므로 데이터 마이그레이션 불필요.
ALTER TABLE conversation_datasets
    ADD COLUMN target_l1  VARCHAR NULL DEFAULT NULL,
    ADD COLUMN difficulty  VARCHAR NULL DEFAULT NULL;

-- 빠른 L1 필터링을 위한 인덱스 (null 제외 — partial index)
CREATE INDEX IF NOT EXISTS idx_conversation_datasets_target_l1
    ON conversation_datasets (target_l1)
    WHERE target_l1 IS NOT NULL;
