# VI 매처 Recall Smoke Baseline

**주의**: 이 문서는 n=20 발화 기반 smoke test 결과이며 통계적 신뢰성이 낮다. 방향성 파악을 위한 1차 추정치이며, full sweep(B-3 full)으로 결론을 확정해야 한다.

---

## 설정

| 항목 | 값 |
|---|---|
| manifest | `AI/datasets/aihub_l2_korean/manifest_speech.v2.jsonl` |
| 필터 | VI (`l1_code == "VI"`), duration 3–7s |
| 샘플 크기 | 20 utterances (seed=42, random shuffle) |
| 체크포인트 | `AI/outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075` |
| 디바이스 | CPU (`device="cpu"`, GPU job 금지 정책 준수) |
| L1 파라미터 | `l1="VIETNAM"`, `surface_policy="all"` |
| 실행 시간 | 총 7.5s, 평균 0.4s/utt (checkpoint 로드 3.6s 별도) |
| 실행일 | 2026-05-18 |

**오디오 처리**: AIHub v2 오디오는 48kHz(일부 44.1kHz). `load_wav`가 16kHz만 허용하므로, `torchaudio.functional.resample`로 in-process 다운샘플링 후 진단 수행.

---

## 결과 요약

| 지표 | 값 |
|---|---|
| 총 진단 utterances | 20 |
| ASR 비어있음(realized_phonemes 없음) | 0 |
| 스킵됨 (high error rate guard) | **4 (20%)** |
| 오류 감지된 utterances | 16 / 20 (80%) |
| L1 시그니처 점화된 utterances | **11 / 20 (55%)** |
| 총 오류 수 | 133 |
| L1 시그니처 점화 오류 수 | 22 |
| **L1 매처 점화율 (오류 기준)** | **22 / 133 = 17%** |

---

## L1 시그니처 분포

| 시그니처 | 점화 횟수 | 설명 |
|---|---|---|
| `VI_CODA_LIQUID_LOSS` | **8** | 종성 ㄹ 탈락/대체 — 가장 빈번 |
| `VI_ASPIRATION_DEFICIT` | 3 | 격음 → 평음 |
| `VI_VOWEL_BACK_MERGER` | 3 | ㅓ/ㅡ/ㅗ 혼동 |
| `VI_DIPHTHONG_SIMPLIFICATION` | 3 | 이중모음 → 단모음 |
| `VI_CODA_NASAL_MERGER` | 2 | 종성 ㄴ/ㅇ 혼동 |
| `VI_CODA_OBSTRUENT_GLOTTAL` | 1 | 종성 폐쇄음 성문화 |
| `VI_SIBILANT_FRICATIVE_FAILURE` | 1 | ㅅ/ㅆ → 파열음 |
| `VI_TENSE_CONSONANT_FAILURE` | 1 | 경음 → 평음/격음 |
| `VI_NORTHERN_R_FRICATIVE` | 0 | 어두 ㄹ → 마찰음 — 미점화 |
| `VI_DIPHTHONG_UI_FAILURE` | 0 | ㅢ 실패 — 미점화 |
| `VI_VOWEL_QUALITY_LAX` | 0 | 모음 distortion — 미점화 (DISTORTION form 필요) |
| `VI_INITIAL_PLAIN_VOICED` | 0 | 어두 평음 유성화 — 미점화 (K-SAMPA 한계) |

---

## 스킵 이유 분석

4개 utterance가 `high error rate` guard에 걸려 진단 없이 스킵됨:

| utterance id | prompt | skipped_reason |
|---|---|---|
| 06960-F-93-VI-A-ATQ005-1551544 | 어느 나라 사람이에요? | high error rate (12/15 = 80%) |
| 12604-F-3-VI-B-ATQ007-2751079 | 지금 어디에 살아요? | high error rate (14/14 = 100%) |
| 11895-F-4-VI-B-ATQ003-2782775 | 생일이 며칠이에요? | high error rate (11/14 = 79%) |
| 08412-M-1-VI-B-ATQ020-1858558 | 이 시험이 끝난 다음에 뭐 하실 거예요? | high error rate (23/29 = 79%) |

이들은 모두 Beginner(1건은 Advance) 등급 학습자로, ASR 출력이 canonical phoneme sequence와 심하게 다를 경우 발동하는 utterance-level guard에 의해 진단이 차단됨. 스킵 자체가 "오류 너무 많음 → 재시도 유도"라는 의미 있는 신호이나, L1 시그니처 분석 관점에서는 손실이 발생함.

---

## 오류 형태 분포 (스킵 제외 16 utt 기준)

| 오류 형태 | 횟수 |
|---|---|
| SUBSTITUTION (대체) | 74 (55.6%) |
| INSERTION (삽입) | 35 (26.3%) |
| OMISSION (탈락) | 24 (18.0%) |

SUBSTITUTION이 절반 이상 — VI 학습자는 음소를 탈락시키기보다 다른 음소로 대체하는 경향.

---

## per-utterance 상세

| id (축약) | prompt | proficiency | n_err | l1_sigs |
|---|---|---|---|---|
| 01724-...-LAR018 | 나는 고기 요리만 시키고 야채는 안 먹는다. | Beginner | 13 | ASPIRATION_DEFICIT, CODA_NASAL_MERGER, VOWEL_BACK_MERGER |
| 00565-...-LAR010 | 집들은 참 좋은데 너무 비싸다. | Intermediate | 1 | (없음) |
| 07845-...-ATQ006 | 좋아하는 음식이 뭐예요? | Beginner | 7 | DIPHTHONG_SIMPLIFICATION |
| 07909-...-LAR002 | 책이 책상 위에 있다. | Beginner | 8 | ASPIRATION_DEFICIT, CODA_OBSTRUENT_GLOTTAL, CODA_NASAL_MERGER |
| 12209-...-LAR011 | 아이가 키우던 개를 잃어버려서 슬퍼해요. | Beginner | 5 | CODA_LIQUID_LOSS |
| 07899-...-LAR024 | 나는 공연 보러 갔을 때가 가장 즐거웠다. | Beginner | 11 | VOWEL_BACK_MERGER(×2), CODA_LIQUID_LOSS |
| 16182-...-LAR011 | 아이가 키우던 개를 잃어버려서 슬퍼해요. | Beginner | 11 | ASPIRATION_DEFICIT, CODA_LIQUID_LOSS, DIPHTHONG_SIMPLIFICATION |
| 07585-...-LAR019 | 사람들은 주택 가격이 떨어지기를 바란다. | Beginner | 4 | CODA_LIQUID_LOSS |
| 13013-...-ATQ008 | 무슨 음악을 자주 들어요? | Advance | 13 | CODA_LIQUID_LOSS |
| 01550-...-ATQ012 | 다음 주말에 뭐 할 거예요? | Beginner | 10 | (없음) |
| 07867-...-ATQ010 | 지난 생일에 무슨 선물을 받았어요? | Beginner | 14 | SIBILANT_FRICATIVE_FAILURE, CODA_LIQUID_LOSS |
| 02661-...-LAR001 | 머리를 잘라야 한다. | Advance | 2 | (없음) |
| 06209-...-ATQ004 | 가족이 몇 명이에요? | Beginner | 8 | DIPHTHONG_SIMPLIFICATION |
| 06960-...-ATQ005 | 어느 나라 사람이에요? | Advance | 0 | (스킵) |
| 01507-...-LAR002 | 책이 책상 위에 있다. | Beginner | 7 | (없음) |
| 12604-...-ATQ007 | 지금 어디에 살아요? | Beginner | 0 | (스킵) |
| 01758-...-ATQ014 | 어떤 음식을 요리할 줄 알아요? | Beginner | 14 | CODA_LIQUID_LOSS(×2), TENSE_CONSONANT_FAILURE |
| 11895-...-ATQ003 | 생일이 며칠이에요? | Beginner | 0 | (스킵) |
| 08412-...-ATQ020 | 이 시험이 끝난 다음에 뭐 하실 거예요? | Beginner | 0 | (스킵) |
| 01348-...-ATQ019 | 돈이 많으면 뭐 하고 싶어요? | Advance | 5 | (없음) |

---

## 해석 및 한계

### 매처가 잘 잡는 패턴
- `VI_CODA_LIQUID_LOSS` (8건): 종성 ㄹ이 들어간 문장에서 일관되게 점화됨. 라이브러리의 73.8% 문장이 coda-ㄹ를 포함하므로 real recall은 이보다 높을 것.
- `VI_ASPIRATION_DEFICIT` + `VI_VOWEL_BACK_MERGER`: 복합 오류를 가진 초급 학습자에서 동시 점화 확인.

### 매처가 못 잡는 패턴 (미점화 원인 추정)
1. **오류가 많지만 L1 시그니처 없음** (01550, 01507, 01348): 오류 형태는 INSERTION/SUBSTITUTION인데 L1 패턴과 맞지 않는 음소 쌍. ASR 아티팩트일 가능성도 있음.
2. **스킵 4건 (20%)**: high error rate guard가 발동하여 진단 자체가 막힘 → 이 utterance들에서 L1 시그니처가 얼마나 나왔을지 불명확.
3. `VI_NORTHERN_R_FRICATIVE`, `VI_DIPHTHONG_UI_FAILURE`, `VI_INITIAL_PLAIN_VOICED`: n=20에서 0건 — 실제 드물거나 K-SAMPA 표현 한계로 ASR이 못 잡는 오류.
4. `VI_VOWEL_QUALITY_LAX`: DISTORTION form이 필요한데 현 ASR이 DISTORTION을 생성하지 않아 미점화.

### 스킵율 20%의 의미
4/20 = 20%가 고-오류율로 스킵됨. 이는 sweep_thresholds 결과(L2 unclear_rate ~60%)보다 낮지만, 체크포인트 및 필터 조건이 다르므로 직접 비교 불가. 스킵된 utterance는 학습자가 prompt를 제대로 읽지 않았거나, 발화 품질 문제일 가능성이 높음.

---

## 후속 권고

1. **B-3 full sweep**: n=200-500으로 확대하여 통계적으로 유의미한 recall 추정. 시그니처별 per-prompt precision/recall 분리 분석.
2. **스킵율 조사**: 스킵된 4건의 오디오를 수동 청취 — off-script 발화인지 vs. 실제 발음 오류인지 구분.
3. **고-L1 recall 문장 라이브러리 우선순위**: coda-ㄹ 2개 이상 포함 문장 + VI 학습자 pool에서 l1_sig 점화율 높은 문장을 "고-신호 학습 컨텐츠"로 마킹하는 후속 분석.
4. **DISTORTION form 활성화**: `VI_VOWEL_QUALITY_LAX` 매처를 실제로 점화하려면 scoring 모듈에서 DISTORTION 형태 탐지가 선행되어야 함 (WS3 이후 과제).
