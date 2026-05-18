-- V7: ZH/JA L1 시나리오 확장 백필 및 신규 INSERT
--
-- 배경:
--   V5 백필 결과: ZH 5건 / JA 2건으로 빈약.
--   ZH/JA cohort 매처 recall smoke (AI/docs/zh-ja-matcher-recall-smoke.md) 기반으로
--   TOP 시그니처에 부합하는 추가 큐레이션 수행.
--
-- ZH TOP 매처 (smoke n=50 기준):
--   ZH_LARYNGEAL_3WAY_CONFUSION  36%  — 평음/경음/격음 3-way 구분
--   ZH_LIQUID_RETROFLEX          26%  — 어두/어중 ㄹ 권설음화
--   ZH_FINAL_STOP_RELEASE        24%  — 종성 ㄱ/ㄷ/ㅂ 미파음
--   ZH_CODA_NASAL_MERGE_N_NG    10%  — 종성 ㄴ/ㅇ 혼동
--
-- JA TOP 매처 (smoke n=50 기준):
--   JA_LARYNGEAL_3WAY_CONFUSION  26%  — 평음/경음/격음 3-way 구분
--   JA_LIQUID_LATERAL            24%  — ら행 → 한국어 ㄹ flap/lateral
--   JA_VOWEL_EO_O_MERGER         20%  — ㅓ↔ㅗ 모음 혼동
--   JA_GLIDE_DROP                18%  — ㅑ/ㅛ/ㅠ 활음 탈락
--   JA_CODA_NASAL_TO_N           18%  — 종성 ㅇ → ㄴ 혼동
--
-- 매칭 원칙 (V5 동일):
--   1. 독립 어절(공백 구분 토큰)에 자극어가 포함된 경우에만 백필.
--   2. 두 개 이상의 L1에 동시 매칭되는 시나리오는 제외(NULL 일반 풀 유지).
--   3. 기존 target_l1이 이미 세팅된 row는 건드리지 않음 (WHERE target_l1 IS NULL).
--   4. 신규 INSERT(Part 2)는 모두 L1 태깅 포함.
--
-- 예상 결과 (dry-run 시뮬레이션):
--   BEFORE (V5 기준)        AFTER V7 (Part 1 + Part 2)
--   ─────────────────────   ──────────────────────────
--   VIETNAM    :  7          VIETNAM    :  7   (변화 없음)
--   CHINA      :  5          CHINA      : 20   (+5 백필, +10 신규)
--   JAPAN      :  2          JAPAN      : 17   (+5 백필, +10 신규)
--   NULL       : 76          NULL       : 66   (-10 백필 차감)
--   ─────────────────────   ──────────────────────────
--   총          90           총         110   (+20 신규 INSERT)
--
--   일반 풀(NULL) 66개 — 권장 최소(50개) 유지.
--
--   difficulty (V7 후, 110개 기준):
--     BEGINNER     : 11
--     INTERMEDIATE : 67
--     ADVANCED     : 32
--
-- dry-run SELECT (V7 적용 전 검증):
--   AI/docs/conversation-l1-aware.md §V7 dry-run 섹션 참고.

-- ============================================================
-- PART 1: 기존 NULL 시나리오 추가 백필
-- ============================================================
-- 아래 UPDATE는 V5에서 놓친 자극어를 V7 확장 규칙으로 태깅.
-- ZH/JA 충돌 없음 확인 완료 (python 분석 기록: zh-ja-matcher-recall-smoke.md §9).

-- ----------------------------------------------------------
-- PART 1-A: CHINA 추가 백필 (+5)
-- ----------------------------------------------------------

-- [ZH-1] ZH_LARYNGEAL_3WAY_CONFUSION: '가격' 포함
--   대상: '시장에서 과일 가격을 흥정' — 가격(가/까/카 3-way 구분 유발)
--   VI충돌: 없음 / JA충돌: 없음
UPDATE conversation_datasets
SET target_l1 = 'CHINA'
WHERE target_l1 IS NULL
  AND question LIKE '%과일 가격을%';

-- [ZH-2] ZH_CODA_NASAL_MERGE_N_NG: '영수증' 포함
--   대상: '마트에서 계산 후 영수증을 받는' — 영수증(ㅇ 종성 혼동 유발)
--   VI충돌: 없음 / JA충돌: 없음
UPDATE conversation_datasets
SET target_l1 = 'CHINA'
WHERE target_l1 IS NULL
  AND question LIKE '%영수증을%';

-- [ZH-3] ZH_LARYNGEAL_3WAY_CONFUSION: '고장' 포함 (평음/격음 페어)
--   대상: '차량 고장으로 도로공사 긴급출동' — 고장(ㄱ 계열 평·격음 구분)
--   주의: '전화하는' 포함이나 V5 VI패턴('신고 전화를' 등)과 불일치 → VI충돌 없음
UPDATE conversation_datasets
SET target_l1 = 'CHINA'
WHERE target_l1 IS NULL
  AND question LIKE '%차량 고장으로%';

-- [ZH-4] ZH_CODA_NASAL_MERGE_N_NG: '송금' 포함 (ㅇ 종성)
--   대상: '해외 송금 방법을 은행 직원에게' — 송금(종성ㅇ 혼동)
--   VI충돌: 없음 / JA충돌: 없음
UPDATE conversation_datasets
SET target_l1 = 'CHINA'
WHERE target_l1 IS NULL
  AND question LIKE '%해외 송금%';

-- [ZH-5] ZH_FINAL_STOP_RELEASE: '적금' 포함 (종성 ㄱ 미파)
--   대상: '적금 상품 이율과 조건을 직원에게'
--   주의: '달라고'가 포함되나 VI_LIQUID('달') 독립 어절 아님 → VI충돌 없음
UPDATE conversation_datasets
SET target_l1 = 'CHINA'
WHERE target_l1 IS NULL
  AND question LIKE '%적금 상품%';

-- ----------------------------------------------------------
-- PART 1-B: JAPAN 추가 백필 (+5)
-- ----------------------------------------------------------

-- [JA-1] JA_SIBILANT_TENSE_CONFUSION: '사이즈' 포함 (ㅅ/ㅆ 구분)
--   대상: '옷 가게에서 사이즈를 문의' — 사이즈(사[sa] 초성 ㅅ 자소 구분)
--   VI충돌: 없음 / ZH충돌: 없음
UPDATE conversation_datasets
SET target_l1 = 'JAPAN'
WHERE target_l1 IS NULL
  AND question LIKE '%사이즈를%';

-- [JA-2] JA_CODA_NASAL_TO_N: '충전' 포함 (종성 ㅇ → ㄴ 혼동)
--   대상: '교통카드 잔액이 부족하다는 안내를 받고 충전하러'
--   VI충돌: 없음 / ZH충돌: 없음
UPDATE conversation_datasets
SET target_l1 = 'JAPAN'
WHERE target_l1 IS NULL
  AND question LIKE '%잔액이 부족하다는%';

-- [JA-3] JA_GLIDE_DROP: '요리' 포함 (ㅛ 활음 탈락)
--   대상: '요리 학원에서 수강 등록 절차를 안내받는'
--   주의: '강' 포함이나 VI의 VI_CODA_NASAL_MERGER('강') 독립 어절 패턴
--   → '수강' 내 '강'은 어절 끝이 아님. '수강'을 독립 어절로 VI매칭 안 함 → VI충돌 없음
UPDATE conversation_datasets
SET target_l1 = 'JAPAN'
WHERE target_l1 IS NULL
  AND question LIKE '%요리 학원에서%';

-- [JA-4] JA_LIQUID_LATERAL: '레슨' 포함 (ら행 ↔ ㄹ lateral)
--   대상: '음악 학원에서 기타 레슨 시간표를 조율'
--   VI충돌: 없음 / ZH충돌: 없음
UPDATE conversation_datasets
SET target_l1 = 'JAPAN'
WHERE target_l1 IS NULL
  AND question LIKE '%기타 레슨%';

-- [JA-5] JA_CODA_NASAL_TO_N + JA_LIQUID_LATERAL: '결석' + '보충' 포함
--   대상: '선생님에게 결석 사유를 설명하고 보충 수업을 요청'
--   VI충돌: 없음 / ZH충돌: 없음
UPDATE conversation_datasets
SET target_l1 = 'JAPAN'
WHERE target_l1 IS NULL
  AND question LIKE '%결석 사유를%';

-- ============================================================
-- PART 2: 신규 시나리오 INSERT (ZH 10개 + JA 10개 = 20개)
-- ============================================================
-- 각 시나리오: L1 자극어 1~2개 자연 포함, 일상 대화체, 기존 90개와 동일 형식
-- '당신은 [상황]. 어떻게 [답변/질문]해야 할까요?'
-- 자극어 → 해당 L1 매처 시그니처 매핑은 각 행 주석 참고.

INSERT INTO conversation_datasets (category, question, target_l1, difficulty, created_at, updated_at)
VALUES

-- ── CHINA 10개 ──────────────────────────────────────────────

    -- [ZH-S1] ZH_LARYNGEAL_3WAY_CONFUSION: 가격/카드 (가·까·카 평·격음 페어)
    ('SHOPPING',
     '당신은 가게에서 가방 가격을 물어보고 카드 결제 여부를 확인하는 상황입니다. 어떻게 질문해야 할까요?',
     'CHINA', 'ADVANCED', NOW(), NOW()),

    -- [ZH-D1] ZH_LARYNGEAL_3WAY_CONFUSION: 카페/가장 (평·격음, 가≠카 구분)
    ('DIRECTIONS',
     '당신은 근처 카페를 찾으며 가장 가까운 곳을 행인에게 물어보는 상황입니다. 어떻게 질문해야 할까요?',
     'CHINA', 'ADVANCED', NOW(), NOW()),

    -- [ZH-E1] ZH_LARYNGEAL_3WAY_CONFUSION: 교통/신고 (ㄱ/ㅋ 혼동 유발)
    ('EMERGENCY',
     '당신은 교통사고 현장을 목격하고 119에 신고해야 하는 상황입니다. 어떻게 답변해야 할까요?',
     'CHINA', 'INTERMEDIATE', NOW(), NOW()),

    -- [ZH-T1] ZH_LIQUID_RETROFLEX: 렌트/반납 (어두 ㄹ 권설음화)
    ('TRANSPORTATION',
     '당신은 렌트한 차량을 반납하면서 기름 보충 여부를 직원에게 확인하는 상황입니다. 어떻게 질문해야 할까요?',
     'CHINA', 'ADVANCED', NOW(), NOW()),

    -- [ZH-A1] ZH_LIQUID_RETROFLEX: 레스토랑 (어두 ㄹ 권설음화)
    ('ACCOMMODATION',
     '당신은 호텔 레스토랑 예약 방법을 프런트 직원에게 묻는 상황입니다. 어떻게 질문해야 할까요?',
     'CHINA', 'INTERMEDIATE', NOW(), NOW()),

    -- [ZH-W1] ZH_LIQUID_RETROFLEX: 자료/리뷰 (어중/어두 ㄹ)
    ('WORK_AND_SCHOOL',
     '당신은 동료에게 회의 자료를 미리 리뷰해 달라고 요청하는 상황입니다. 어떻게 질문해야 할까요?',
     'CHINA', 'INTERMEDIATE', NOW(), NOW()),

    -- [ZH-M1] ZH_FINAL_STOP_RELEASE: 직접/연락 (종성 ㄱ 미파)
    ('MEDICAL',
     '당신은 직접 병원에 연락해서 예약을 확인하는 상황입니다. 어떻게 답변해야 할까요?',
     'CHINA', 'INTERMEDIATE', NOW(), NOW()),

    -- [ZH-B1] ZH_FINAL_STOP_RELEASE: 적금/해지 (종성 ㄱ 미파)
    ('BANKING',
     '당신은 은행에서 적금 상품 중도 해지가 가능한지 직원에게 묻는 상황입니다. 어떻게 질문해야 할까요?',
     'CHINA', 'ADVANCED', NOW(), NOW()),

    -- [ZH-L1] ZH_CODA_NASAL_MERGE_N_NG: 공연/관람/온라인 (종성 ㄴ/ㅇ)
    ('LEISURE',
     '당신은 공연을 관람한 후 온라인에 후기를 남기는 방법을 묻는 상황입니다. 어떻게 질문해야 할까요?',
     'CHINA', 'ADVANCED', NOW(), NOW()),

    -- [ZH-W2] ZH_CODA_NASAL_MERGE_N_NG: 강의/공유 (종성 ㄴ/ㅇ)
    ('WORK_AND_SCHOOL',
     '당신은 강의 내용을 정리해서 팀원들과 공유하겠다고 팀장에게 보고하는 상황입니다. 어떻게 답변해야 할까요?',
     'CHINA', 'ADVANCED', NOW(), NOW()),

-- ── JAPAN 10개 ──────────────────────────────────────────────

    -- [JA-S1] JA_LARYNGEAL_3WAY_CONFUSION: 가방/가격/깎아 (가·까·카 3-way)
    ('SHOPPING',
     '당신은 마음에 드는 가방의 가격이 비싸 가게 직원에게 할인을 요청하는 상황입니다. 어떻게 질문해야 할까요?',
     'JAPAN', 'ADVANCED', NOW(), NOW()),

    -- [JA-D1] JA_LARYNGEAL_3WAY_CONFUSION: 가장/가까운 (가 계열 평음)
    ('DIRECTIONS',
     '당신은 가장 가까운 편의점 위치를 행인에게 물어보는 상황입니다. 어떻게 질문해야 할까요?',
     'JAPAN', 'INTERMEDIATE', NOW(), NOW()),

    -- [JA-M1] JA_LIQUID_LATERAL: 복용/약 (ら행 ↔ ㄹ lateral)
    ('MEDICAL',
     '당신은 의사에게 현재 복용 중인 약을 다른 약과 같이 먹어도 되는지 묻는 상황입니다. 어떻게 질문해야 할까요?',
     'JAPAN', 'ADVANCED', NOW(), NOW()),

    -- [JA-T1] JA_LIQUID_LATERAL: 열차/번호 (ㄹ lateral)
    ('TRANSPORTATION',
     '당신은 열차 안에서 좌석 번호가 맞는지 옆 승객에게 확인하는 상황입니다. 어떻게 질문해야 할까요?',
     'JAPAN', 'ADVANCED', NOW(), NOW()),

    -- [JA-A1] JA_VOWEL_EO_O_MERGER: 보증금/돌려받 (ㅗ 모음)
    ('ACCOMMODATION',
     '당신은 체크아웃 시 보증금을 돌려받는 방법을 프런트에 묻는 상황입니다. 어떻게 질문해야 할까요?',
     'JAPAN', 'ADVANCED', NOW(), NOW()),

    -- [JA-B1] JA_VOWEL_EO_O_MERGER: 소득/공제/처리 (ㅗ/ㅓ 모음)
    ('BANKING',
     '당신은 은행에서 소득공제 신청 절차를 직원에게 문의하는 상황입니다. 어떻게 질문해야 할까요?',
     'JAPAN', 'INTERMEDIATE', NOW(), NOW()),

    -- [JA-E1] JA_GLIDE_DROP: 야외 (ㅑ 활음 탈락)
    ('EMERGENCY',
     '당신은 구급차가 도착하기 전 야외에서 환자를 돌봐야 하는 상황입니다. 어떻게 답변해야 할까요?',
     'JAPAN', 'INTERMEDIATE', NOW(), NOW()),

    -- [JA-L1] JA_GLIDE_DROP: 요가 (ㅛ 활음 탈락)
    ('LEISURE',
     '당신은 처음 참여하는 요가 수업 시작 시간을 강사에게 확인하는 상황입니다. 어떻게 질문해야 할까요?',
     'JAPAN', 'ADVANCED', NOW(), NOW()),

    -- [JA-W1] JA_CODA_NASAL_TO_N: 발표/연습 (종성 ㅇ → ㄴ)
    ('WORK_AND_SCHOOL',
     '당신은 발표 준비가 끝나고 팀원에게 연습을 한번 더 해보자고 제안하는 상황입니다. 어떻게 질문해야 할까요?',
     'JAPAN', 'ADVANCED', NOW(), NOW()),

    -- [JA-D2] JA_CODA_NASAL_TO_N: 근방/공간 (종성 ㅇ → ㄴ)
    ('DIRECTIONS',
     '당신은 근방에서 주차 공간을 찾지 못해 지나가는 사람에게 도움을 요청하는 상황입니다. 어떻게 질문해야 할까요?',
     'JAPAN', 'ADVANCED', NOW(), NOW());

-- ============================================================
-- DRY-RUN 검증 (V7 적용 후 실행)
-- ============================================================
/*
-- [DRY-1] target_l1 분포 확인
SELECT COALESCE(target_l1, 'NULL') AS target_l1, COUNT(*) AS cnt
FROM conversation_datasets
GROUP BY target_l1
ORDER BY 1;
-- 기대값: CHINA 20 / JAPAN 17 / VIETNAM 7 / NULL 66 (총 110)

-- [DRY-2] 일반 풀 크기 (권장 50개 이상)
SELECT COUNT(*) AS general_pool_count
FROM conversation_datasets
WHERE target_l1 IS NULL;
-- 기대값: 66

-- [DRY-3] difficulty 분포
SELECT COALESCE(difficulty, 'NULL') AS difficulty, COUNT(*) AS cnt
FROM conversation_datasets
GROUP BY difficulty
ORDER BY 1;
-- 기대값: ADVANCED 32 / BEGINNER 11 / INTERMEDIATE 67 (총 110)

-- [DRY-4] category × target_l1 매트릭스
SELECT category,
       SUM(CASE WHEN target_l1 = 'CHINA'   THEN 1 ELSE 0 END) AS ZH,
       SUM(CASE WHEN target_l1 = 'JAPAN'   THEN 1 ELSE 0 END) AS JA,
       SUM(CASE WHEN target_l1 = 'VIETNAM' THEN 1 ELSE 0 END) AS VI,
       SUM(CASE WHEN target_l1 IS NULL     THEN 1 ELSE 0 END) AS general
FROM conversation_datasets
GROUP BY category
ORDER BY category;
-- 기대값: 각 카테고리에 ZH/JA 최소 1개씩, NULL 최소 5개 이상
*/
