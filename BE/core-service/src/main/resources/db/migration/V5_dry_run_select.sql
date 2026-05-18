-- V5 dry-run SELECT 검증 쿼리
-- 목적: V5 마이그레이션 적용 전/후 예상 결과 확인 (DB 변경 없음)
-- 실행 방법: psql 또는 DBeaver에서 직접 실행. conversation_datasets 테이블 조회만 함.
--
-- 사전 요구사항: V4 마이그레이션까지 적용된 상태 (target_l1, difficulty 칼럼 존재)
-- V5 미적용 상태에서 실행하면 "적용 후 예상값" 열만 확인 가능.

-- ============================================================
-- SECTION 1: difficulty 백필 예상 결과
-- ============================================================
SELECT
    'BEGINNER (<=42)'    AS bucket,
    COUNT(*)             AS row_count
FROM conversation_datasets
WHERE length(question) <= 42
UNION ALL
SELECT
    'INTERMEDIATE (43-52)',
    COUNT(*)
FROM conversation_datasets
WHERE length(question) > 42 AND length(question) <= 52
UNION ALL
SELECT
    'ADVANCED (>52)',
    COUNT(*)
FROM conversation_datasets
WHERE length(question) > 52
ORDER BY 1;

-- 기대값: BEGINNER=11, INTERMEDIATE=60, ADVANCED=19

-- ============================================================
-- SECTION 2: target_l1 백필 예상 결과 — VIETNAM 대상 rows
-- ============================================================
SELECT
    id,
    category,
    length(question) AS q_len,
    left(question, 50) AS question_preview,
    'VIETNAM' AS expected_target_l1
FROM conversation_datasets
WHERE (
    -- VI_CODA_LIQUID: 가는 길을 (충돌 없는 경우만)
    (
        (question LIKE '% 길을%' OR question LIKE '%가는 길을%')
        AND question NOT LIKE '%사람이%'
        AND question NOT LIKE '%사람에게%'
        AND question NOT LIKE '%사람 옆%'
        AND question NOT LIKE '%사람들%'
    )
    OR
    -- VI_TENSE: 짐 (충돌 없음)
    (
        (question LIKE '% 짐을%' OR question LIKE '% 짐%')
        AND question NOT LIKE '%사람%'
    )
    OR
    -- VI_CODA_NASAL: 전화
    (
        question LIKE '%신고 전화를%'
        OR question LIKE '%전화로 변경%'
        OR question LIKE '%전화로 묻는%'
        OR question LIKE '%의심 전화를%'
    )
)
ORDER BY category, id;

-- ============================================================
-- SECTION 3: target_l1 백필 예상 결과 — JAPAN 대상 rows
-- ============================================================
SELECT
    id,
    category,
    length(question) AS q_len,
    left(question, 50) AS question_preview,
    'JAPAN' AS expected_target_l1
FROM conversation_datasets
WHERE (
    -- JA_EPEN: 책의/책을 (독서모임 달-책 충돌 제외)
    (
        (question LIKE '% 책의%' OR question LIKE '% 책을%')
        AND question NOT LIKE '%이번 달 책%'
    )
    OR
    -- JA_EPEN: 처방받은 약의
    question LIKE '%처방받은 약의%'
)
ORDER BY category, id;

-- ============================================================
-- SECTION 4: target_l1 백필 예상 결과 — CHINA 대상 rows
-- ============================================================
SELECT
    id,
    category,
    length(question) AS q_len,
    left(question, 50) AS question_preview,
    'CHINA' AS expected_target_l1
FROM conversation_datasets
WHERE (
    -- ZH_LIQUID: 사람 (충돌 없는 경우만)
    (
        (question LIKE '% 사람에게%' OR question LIKE '% 사람이%')
        AND question NOT LIKE '%길에서%'
        AND question NOT LIKE '%약을%'
    )
    OR
    -- ZH_LIQUID: 렌터카
    question LIKE '%렌터카%'
    OR
    -- ZH_LIQUID: 라켓
    question LIKE '%라켓%'
    OR
    -- ZH_CODA_NASAL: 방이 (흡연실로 배정된 방)
    question LIKE '% 방이%'
)
ORDER BY category, id;

-- ============================================================
-- SECTION 5: 충돌 시나리오 확인 (복수 L1 매칭 — 일반 풀 유지)
-- ============================================================
SELECT
    id,
    category,
    left(question, 60) AS question_preview,
    'MULTI-L1 → NULL' AS note
FROM conversation_datasets
WHERE (
    -- '길에서 사람' → VI + ZH
    (question LIKE '% 길%' AND question LIKE '% 사람%')
    OR
    -- '달 책' (독서 모임) → VI + JA + ZH
    question LIKE '%이번 달 책%'
    OR
    -- '약 사람' → JA + ZH
    (question LIKE '%약을%' AND question LIKE '% 사람%')
)
ORDER BY id;

-- ============================================================
-- SECTION 6: V5 적용 후 전체 분포 확인 쿼리
-- (V5 적용 후 실행)
-- ============================================================

/*
-- target_l1 × difficulty 매트릭스
SELECT
    COALESCE(target_l1, 'NULL') AS target_l1,
    COALESCE(difficulty, 'NULL') AS difficulty,
    COUNT(*) AS cnt
FROM conversation_datasets
GROUP BY target_l1, difficulty
ORDER BY target_l1, difficulty;

-- category × target_l1 균형 확인
SELECT
    category,
    COALESCE(target_l1, 'NULL') AS target_l1,
    COUNT(*) AS cnt
FROM conversation_datasets
GROUP BY category, target_l1
ORDER BY category, target_l1;

-- 일반 풀(NULL/NULL) 크기 — 최소 50개 유지 권장
SELECT COUNT(*) AS general_pool_count
FROM conversation_datasets
WHERE target_l1 IS NULL;
*/
