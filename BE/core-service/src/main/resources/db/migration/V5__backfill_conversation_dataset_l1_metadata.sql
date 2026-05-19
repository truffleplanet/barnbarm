-- V5: L1-aware 시나리오 큐레이션 백필
--
-- 목적: 90개 conversation_dataset 시나리오에 target_l1 / difficulty 메타데이터를 채워
--       V4 가중 픽(findRandomByCategoryAndL1Preference) 이 cold-start 폴백 없이 동작하도록 함.
--
-- 매칭 원칙:
--   1. target_l1 — DRILL_BANK 자극어가 독립 어절(공백 구분 토큰)로 포함된 경우에만 백필.
--      두 개 이상의 L1에 동시 매칭되는 시나리오는 제외(target_l1=NULL 일반 풀로 유지).
--   2. difficulty — prompt 글자수 기준 자동 추정:
--        BEGINNER     : length(question) <= 42
--        INTERMEDIATE : 42 < length(question) <= 52
--        ADVANCED     : length(question) >  52
--   3. DELETE/INSERT 금지. UPDATE만 사용.
--
-- 예상 결과(dry-run SELECT로 확인 가능):
--   target_l1 VIETNAM  :  7 rows
--   target_l1 JAPAN    :  2 rows
--   target_l1 CHINA    :  5 rows
--   target_l1 NULL     : 76 rows (일반 풀, 다양성 충분)
--   difficulty BEGINNER     : 11 rows
--   difficulty INTERMEDIATE : 60 rows
--   difficulty ADVANCED     : 19 rows
--
-- 운영자 보정 워크플로우:
--   이 SQL 적용 후 target_l1별 카운트를 확인하고,
--   AI/docs/conversation-l1-aware.md §4 보정 테이블을 참고해 수동 조정.

-- ============================================================
-- STEP 1: difficulty 백필 (전체 90개 → 글자수 기준)
-- ============================================================

UPDATE conversation_datasets
SET difficulty = 'BEGINNER'
WHERE difficulty IS NULL
  AND length(question) <= 42;

UPDATE conversation_datasets
SET difficulty = 'INTERMEDIATE'
WHERE difficulty IS NULL
  AND length(question) > 42
  AND length(question) <= 52;

UPDATE conversation_datasets
SET difficulty = 'ADVANCED'
WHERE difficulty IS NULL
  AND length(question) > 52;

-- ============================================================
-- STEP 2: target_l1 백필 — VIETNAM
--
-- 자극 패턴:
--   VI_CODA_LIQUID_LOSS   : '달', '물', '길' (종성 ㄹ 탈락)
--   VI_TENSE_CONSONANT    : '짐' (경음 자음)
--   VI_CODA_NASAL_MERGER  : '전화', '산', '강' (종성 비음 혼동)
--
-- 복수 L1 충돌 제외:
--   '길에서 사람' → VI + ZH 동시 매칭 → 제외
--   '달 책' (독서 모임) → VI + JA + ZH 동시 매칭 → 제외
-- ============================================================

-- VI_CODA_LIQUID_LOSS: '길' 포함 시나리오 (처음 방문한 도시 길 묻기, 우체국 가는 길)
-- 주의: '길에서 사람' 시나리오는 ZH(사람)와 충돌하므로 exclusion 조건 추가
UPDATE conversation_datasets
SET target_l1 = 'VIETNAM'
WHERE target_l1 IS NULL
  AND (
      question LIKE '% 길을%'
      OR question LIKE '% 길을%'
      OR question LIKE '%가는 길을%'
  )
  AND question NOT LIKE '%사람이%'
  AND question NOT LIKE '%사람에게%'
  AND question NOT LIKE '%사람 옆%'
  AND question NOT LIKE '%사람들%';

-- VI_TENSE_CONSONANT: '짐' 포함 (게스트하우스 짐 맡기기)
UPDATE conversation_datasets
SET target_l1 = 'VIETNAM'
WHERE target_l1 IS NULL
  AND (
      question LIKE '% 짐을%'
      OR question LIKE '% 짐%'
  )
  AND question NOT LIKE '%사람%';

-- VI_CODA_NASAL_MERGER: '전화' 포함 시나리오
--   - '교통사고 현장에서 112에 신고 전화를 하는'
--   - '진료 예약을 전화로 변경하는'
--   - '모텔 예약 시 주차 가능 여부를 전화로 묻는'
--   - '보이스피싱 의심 전화를 받고' → 길이 54 (ADVANCED)
UPDATE conversation_datasets
SET target_l1 = 'VIETNAM'
WHERE target_l1 IS NULL
  AND (
      question LIKE '%신고 전화를%'
      OR question LIKE '%전화로 변경%'
      OR question LIKE '%전화로 묻는%'
      OR question LIKE '%의심 전화를%'
  );

-- ============================================================
-- STEP 3: target_l1 백필 — JAPAN
--
-- 자극 패턴:
--   JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE: '책', '약' (받침 뒤 모음 첨가 오류)
--
-- 복수 L1 충돌 제외:
--   '달 책' (독서 모임 이번 달 책) → VI + JA + ZH 동시 매칭 → 제외
-- ============================================================

-- JA_EPEN: '책' 포함 — 서점에서 특정 책의 위치
UPDATE conversation_datasets
SET target_l1 = 'JAPAN'
WHERE target_l1 IS NULL
  AND (
      question LIKE '% 책의%'
      OR question LIKE '% 책을%'
  )
  AND question NOT LIKE '%이번 달 책%';

-- JA_EPEN: '약' 포함 — 처방받은 약의 부작용
UPDATE conversation_datasets
SET target_l1 = 'JAPAN'
WHERE target_l1 IS NULL
  AND (
      question LIKE '%처방받은 약의%'
  );

-- ============================================================
-- STEP 4: target_l1 백필 — CHINA
--
-- 자극 패턴:
--   ZH_LIQUID_RETROFLEX: '사람', '라켓', '렌터카' (권설음 ㄹ 혼동)
--   ZH_CODA_NASAL_MERGE_N_NG: '방' 독립 어절 (흡연실→방, ㄴ/ㅇ 혼동)
--
-- 복수 L1 충돌 제외:
--   '길에서 사람' → VI(길) + ZH(사람) 동시 → 제외
--   '약 복용한 사람' → JA(약) + ZH(사람) 동시 → 제외
-- ============================================================

-- ZH_LIQUID_RETROFLEX: '사람' 포함 — 충돌 없는 3개만
--   '주변 사람에게 심폐소생술' (no VI, no JA)
--   '다른 사람이 앉아있어' (no VI, no JA)
UPDATE conversation_datasets
SET target_l1 = 'CHINA'
WHERE target_l1 IS NULL
  AND (
      question LIKE '% 사람에게%'
      OR question LIKE '% 사람이%'
  )
  AND question NOT LIKE '%길에서%'
  AND question NOT LIKE '%약을%';

-- ZH_LIQUID_RETROFLEX: '렌터카' 포함 — 렌터카 반납 시나리오
UPDATE conversation_datasets
SET target_l1 = 'CHINA'
WHERE target_l1 IS NULL
  AND question LIKE '%렌터카%';

-- ZH_LIQUID_RETROFLEX: '라켓' 포함 — 배드민턴 라켓 추천
UPDATE conversation_datasets
SET target_l1 = 'CHINA'
WHERE target_l1 IS NULL
  AND question LIKE '%라켓%';

-- ZH_CODA_NASAL_MERGE_N_NG: '방이' 포함 — 예약한 방이 흡연실
UPDATE conversation_datasets
SET target_l1 = 'CHINA'
WHERE target_l1 IS NULL
  AND question LIKE '% 방이%';
