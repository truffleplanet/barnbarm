-- WS4 — phoneme-level 발음 진단 결과를 통째로 저장하는 jsonb 컬럼 추가.
-- ai-service가 ``model_dump(mode="json", exclude_none=True)``로 직렬화한 JSON
-- 객체(또는 배열)를 그대로 보관한다. WS7에서 통계용 자식 엔티티
-- ``user_practice_phonemes``로 정규화할 때까지는 이 단일 컬럼이 SoT.
ALTER TABLE user_practices
    ADD COLUMN feedback_json jsonb NULL;
