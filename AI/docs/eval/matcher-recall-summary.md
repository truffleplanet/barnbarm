> **통합 출처**: vi-matcher-recall-full.md + zh-ja-matcher-recall-full.md + zh-ja-matcher-cycle5.md를 통합한 것

# L1 매처 Recall Sweep — 통합 요약

VI / ZH / JA L1 발음 매처(L1Signature matcher)의 recall sweep 결과를 통합 정리한 문서.  
측정 기준: n=500, seed=42, stratified by (proficiency × topik_level), AIHub L2 Korean.  
체크포인트: `outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075` (Stage 3 balanced, test PER 7.07%).

---

## 개요

### 3코호트 Top-line 비교

| cohort | n | any_error % | L1 sig utt recall | 95% Wilson CI | gap (error − l1_sig) | total errors | tagged errors % | 매처 cycle |
|---|---:|---:|---:|---|---:|---:|---:|---|
| **VI** | 500 | 85.2% | **79.0%** (cycle 2 최종) | — | 6.2pp | 3,961 | 19.1% (cycle 0 기준) | cycle 2 |
| **ZH** | 500 | 78.4% | **71.2%** (cycle 3) → **~74.0%** (cycle 5 추정) | [67.1%, 75.0%] | 7.2pp → ~4.4pp | 3,420 | 29.5% | cycle 3 → 5 |
| **JA** | 500 | 84.6% | **78.0%** (cycle 3) → **~79.4%** (cycle 5 추정) | [74.2%, 81.4%] | 6.6pp → ~5.2pp | 3,689 | 31.1% | cycle 3 → 5 |

> cycle 5 수치(ZH/JA)는 cycle-4 캐시 추정값 (offline replay 불가). VI cycle 2는 실측값.

---

## VI 매처

### 설정

| 항목 | 값 |
|---|---|
| manifest | `manifest_speech.v2.jsonl` (VI 45,063 candidates after 필터) |
| 체크포인트 | `checkpoint-49075` (Stage 3 balanced) |
| 실행일 | 2026-05-18 |
| surface_policy | `all` |
| 임계값 | `min_posterior=0.40`, `max_gop_ratio=0.75`, `max_len_dev=1.0`, `max_error_rate=0.70` |

### VI Cycle 0 (초기 측정) — n=500 전체 결과

| 지표 | 값 |
|---|---|
| 스킵됨 (high error rate guard) | 67 / 500 (13.4%) |
| 오류 감지 utterances | 426 / 500 (85.2%) |
| L1 시그니처 점화 utterances | 336 / 500 (67.2%) |
| 총 raw 오류 수 | 3,961 |
| L1 시그니처 점화 오류 수 | 757 |
| **L1 매처 점화율 (오류 기준)** | **757 / 3,961 = 19.1%** |
| coverage gap | 90 / 426 = 21.1% |

### VI 시그니처별 점화 빈도 (cycle 0, n=500)

| 시그니처 | utt 수 | utt % | 95% CI | err 수 | err % |
|---|---:|---:|---|---:|---:|
| `VI_CODA_LIQUID_LOSS` | 147 | 29.4% | [25.6, 33.5] | 171 | 4.3% |
| `VI_VOWEL_BACK_MERGER` | 103 | 20.6% | [17.3, 24.4] | 120 | 3.0% |
| `VI_TENSE_CONSONANT_FAILURE` | 90 | 18.0% | [14.9, 21.6] | 101 | 2.5% |
| `VI_DIPHTHONG_SIMPLIFICATION` | 90 | 18.0% | [14.9, 21.6] | 104 | 2.6% |
| `VI_ASPIRATION_DEFICIT` | 74 | 14.8% | [12.0, 18.2] | 81 | 2.0% |
| `VI_CODA_NASAL_MERGER` | 65 | 13.0% | [10.3, 16.2] | 78 | 2.0% |
| `VI_INITIAL_PLAIN_VOICED` | 42 | 8.4% | [6.3, 11.2] | 45 | 1.1% |
| `VI_CODA_OBSTRUENT_GLOTTAL` | 31 | 6.2% | [4.4, 8.7] | 34 | 0.9% |
| `VI_SIBILANT_FRICATIVE_FAILURE` | 19 | 3.8% | [2.4, 5.9] | 21 | 0.5% |
| `VI_NORTHERN_R_FRICATIVE` | 2 | 0.4% | [0.1, 1.4] | 2 | 0.1% |
| `VI_DIPHTHONG_UI_FAILURE` | 0 | 0.0% | [0.0, 0.8] | 0 | 0.0% |
| `VI_VOWEL_QUALITY_LAX` | 0 | 0.0% | [0.0, 0.8] | 0 | 0.0% |
| `VI_TONAL_INTERFERENCE` | 0 | 0.0% | [0.0, 0.8] | 0 | 0.0% |

### VI 매처 보강 이력 (cycle 1 → cycle 2)

#### Cycle 1 보강 (2026-05-18)

변경 내용:
- `VI_VOWEL_BACK_MERGER` 확장: `BACK_VOWELS_MERGED`에 `aa`(ㅏ) 추가
- `VI_ONSET_LARYNGEAL_OVERSHOOT` 신규 추가: onset 평음→경음/격음 방향

| 지표 | cycle 0 | cycle 1 | 변화 |
|---|---:|---:|---|
| L1 시그니처 점화 utt | 336 / 500 | 383 / 500 | **+47** |
| utterance recall | 67.2% | **76.6%** | **+9.4 pp** |
| coverage gap | 21.1% | **10.1%** | **−11.0 pp** |

주요 변화:
- `VI_ONSET_LARYNGEAL_OVERSHOOT` 신규: 0 → 187 utt
- `VI_VOWEL_BACK_MERGER`: 103 → 175 utt (+72, ㅏ 확장 효과)

pytest: `392 passed, 2 skipped`

#### Cycle 2 보강 (2026-05-18)

변경 내용:
- `VI_CODA_NASAL_MERGER` OMISSION 패턴 추가 (form=OMISSION, canon_in=NASALS, position=coda, specificity=3)
- `VI_VOWEL_HEIGHT_MERGER` 신규 추가: uu↔oo + ee↔ii (원순/전설 고·중 혼동)

| 지표 | cycle 1 | cycle 2 | 변화 |
|---|---:|---:|---|
| L1 시그니처 점화 utt | 383 / 500 | 395 / 500 | **+12** |
| utterance recall | 76.6% | **79.0%** | **+2.4 pp** |
| coverage gap | 10.1% | **7.3%** | **−2.8 pp** |

주요 변화:
- `VI_CODA_NASAL_MERGER`: 65 → 129 utt (+64, OMISSION 패턴 효과)
- `VI_VOWEL_HEIGHT_MERGER` 신규: 0 → 88 utt

pytest: `402 passed, 2 skipped`

### VI Proficiency × TOPIK 분포

**Proficiency별 (cycle 0 기준):**

| Proficiency | n | 스킵 | L1 hit (%) | TOP 시그니처 |
|---|---:|---|---:|---|
| Beginner | 344 | 45 (13.1%) | 242 (70.3%) | CODA_LIQUID_LOSS, VOWEL_BACK_MERGER, TENSE_CONSONANT_FAILURE |
| Advance | 101 | 18 (17.8%) | 54 (53.5%) | CODA_LIQUID_LOSS, DIPHTHONG_SIMPLIFICATION, VOWEL_BACK_MERGER |
| Intermediate | 51 | 3 (5.9%) | 37 (72.5%) | CODA_LIQUID_LOSS, DIPHTHONG_SIMPLIFICATION, VOWEL_BACK_MERGER |
| Fluent | 4 | 1 (25.0%) | 3 (75.0%) | — (저 표본) |

**TOPIK별 (cycle 0 기준):**

| TOPIK | n | 스킵 | L1 hit (%) | TOP 시그니처 |
|---|---:|---|---:|---|
| 0 | 277 | 36 | 197 (71.1%) | CODA_LIQUID_LOSS, TENSE_CONSONANT_FAILURE, VOWEL_BACK_MERGER |
| 1 | 26 | 5 | 18 (69.2%) | CODA_LIQUID_LOSS, VOWEL_BACK_MERGER, TENSE_CONSONANT_FAILURE |
| 2 | 67 | 7 | 47 (70.1%) | CODA_LIQUID_LOSS, VOWEL_BACK_MERGER, TENSE_CONSONANT_FAILURE |
| 3 | 20 | 1 | 13 (65.0%) | CODA_LIQUID_LOSS, VOWEL_BACK_MERGER, DIPHTHONG_SIMPLIFICATION |
| 4 | 34 | 6 | 19 (55.9%) | DIPHTHONG_SIMPLIFICATION, CODA_NASAL_MERGER, VOWEL_BACK_MERGER |
| 5 | 40 | 7 | 24 (60.0%) | CODA_LIQUID_LOSS, DIPHTHONG_SIMPLIFICATION, ASPIRATION_DEFICIT |
| 6 | 36 | 5 | 18 (50.0%) | CODA_LIQUID_LOSS, DIPHTHONG_SIMPLIFICATION, VOWEL_BACK_MERGER |

TOPIK 4–6에서 L1 hit 50–60%로 하락. CODA_LIQUID_LOSS는 모든 등급에서 TOP 1–2 유지.

### VI 주요 미커버 오류 (cycle 0 TOP 20)

| count | op | canon | realized | position |
|---|---|---|---|---|
| 81 | substitute | vv | aa | nucleus |
| 67 | delete | nn | — | coda |
| 62 | substitute | k0 | kk | onset |
| 55 | substitute | k0 | kh | onset |
| 54 | delete | aa | — | nucleus |
| 52 | substitute | uu | oo | nucleus |
| 52 | delete | ii | — | nucleus |
| 52 | delete | nn | — | onset |

- `vv→aa` (81건): `VI_VOWEL_BACK_MERGER` cycle 1 보강으로 해소
- `k0→kk`, `k0→kh`: `VI_ONSET_LARYNGEAL_OVERSHOOT` cycle 1 신설로 해소
- `nn→ε` coda (67건): `VI_CODA_NASAL_MERGER` OMISSION cycle 2 보강으로 해소

---

## ZH·JA 매처

### 설정

| 항목 | 값 |
|---|---|
| manifest | `manifest_speech.v3.jsonl` (ZH 47,288 / JA 28,156 utt, dur 3–10s 필터 후) |
| 체크포인트 | `checkpoint-49075` (동일) |
| 수집 스크립트 | `AI/scripts/collect_cnjp_diagnoses_n500.py` |
| 측정일 | 2026-05-19 |
| surface_policy | `all` |

### ZH 시그니처별 점화 빈도 (cycle 3, n=500)

총 raw errors: 3,420 / tagged: 1,010 (29.5%)

| 시그니처 | utt 수 | utt % | 95% CI | err 수 | 비고 |
|---|---:|---:|---|---:|---|
| `ZH_LIQUID_RETROFLEX` | 123 | 24.6% | [21.0, 28.6] | 150 | |
| `ZH_ONSET_LARYNGEAL_OVERSHOOT` ★ | 112 | 22.4% | [19.0, 26.3] | 139 | cycle 3 신설 |
| `ZH_CODA_NASAL_CONFUSION` ★ | 104 | 20.8% | [17.5, 24.6] | 135 | cycle 3 보강 |
| `ZH_VOWEL_EO_O_MERGER` ★ | 102 | 20.4% | [17.1, 24.2] | 116 | cycle 3 신설 |
| `ZH_FINAL_STOP_RELEASE` | 95 | 19.0% | [15.8, 22.7] | 133 | |
| `ZH_LARYNGEAL_3WAY_CONFUSION` | 66 | 13.2% | [10.5, 16.4] | 70 | |
| `ZH_LIQUID_NASAL_CONFUSION` | 49 | 9.8% | [7.5, 12.7] | 61 | |
| `ZH_CODA_OBSTRUENT_LOSS` | 48 | 9.6% | [7.3, 12.5] | 53 | |
| `ZH_VOWEL_HEIGHT_MERGER` ★ | 43 | 8.6% | [6.4, 11.4] | 45 | cycle 3 신설 |
| `ZH_CODA_NASAL_MERGE_N_NG` | 35 | 7.0% | [5.1, 9.6] | 39 | |
| `ZH_ASPIRATION_DEFICIT` | 28 | 5.6% | [3.9, 8.0] | 33 | |
| `ZH_VOWEL_EO_EU_CONFUSION` | 21 | 4.2% | [2.8, 6.3] | 24 | |
| `ZH_VOWEL_EU_U_MERGER` | 12 | 2.4% | [1.4, 4.1] | 12 | |
| `ZH_TONAL_INTERFERENCE` | 0 | 0.0% | [0.0, 0.8] | 0 | 운율 매처 별도 필요 |

### JA 시그니처별 점화 빈도 (cycle 3, n=500)

총 raw errors: 3,689 / tagged: 1,146 (31.1%)

| 시그니처 | utt 수 | utt % | 95% CI | err 수 | 비고 |
|---|---:|---:|---|---:|---|
| `JA_LARYNGEAL_3WAY_CONFUSION` | 157 | 31.4% | [27.5, 35.6] | 215 | |
| `JA_VOWEL_EO_O_MERGER` ★ | 151 | 30.2% | [26.3, 34.4] | 196 | cycle 3 신설 |
| `JA_LIQUID_LATERAL` | 113 | 22.6% | [19.2, 26.5] | 134 | |
| `JA_CODA_NASAL_TO_N` | 105 | 21.0% | [17.7, 24.8] | 109 | |
| `JA_CODA_NASAL_OMISSION` ★ | 94 | 18.8% | [15.6, 22.5] | 119 | cycle 3 신설 |
| `JA_GLIDE_DROP` | 82 | 16.4% | [13.4, 19.9] | 91 | |
| `JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE` | 56 | 11.2% | [8.7, 14.3] | 63 | |
| `JA_HEAVY_ASPIRATION` | 56 | 11.2% | [8.7, 14.3] | 63 | |
| `JA_VOWEL_EU_U_MERGER` ★ | 55 | 11.0% | [8.5, 14.0] | 58 | cycle 3 신설 |
| `JA_TENSE_AS_PLAIN` | 40 | 8.0% | [5.9, 10.7] | 44 | |
| `JA_INITIAL_PLAIN_VOICING` | 28 | 5.6% | [3.9, 8.0] | 33 | |
| `JA_SIBILANT_TENSE_CONFUSION` | 19 | 3.8% | [2.4, 5.9] | 19 | |
| `JA_VOWEL_WI_MERGER` ★ | 2 | 0.4% | [0.1, 1.4] | 2 | cycle 3 신설, 자극 희소 |
| `JA_MORA_TIMING` | 0 | 0.0% | [0.0, 0.8] | 0 | 운율 매처 별도 필요 |

### ZH·JA Proficiency × TOPIK 분포 (cycle 3, n=500)

**ZH Proficiency별:**

| Proficiency | n | l1_sig % | 95% CI |
|---|---:|---:|---|
| Beginner | 112 | 80.4% | [72.0, 86.7] |
| Intermediate | 133 | 71.4% | [63.2, 78.4] |
| Advance | 189 | 71.4% | [64.6, 77.4] |
| Fluent | 66 | 54.5% | [42.6, 66.0] |

**ZH TOPIK별:**

| TOPIK | n | l1_sig % | 95% CI |
|---|---:|---:|---|
| TOPIK? (unscored) | 112 | 81.2% | [73.0, 87.4] |
| TOPIK4 | 53 | 81.1% | [68.6, 89.4] |
| TOPIK5 | 73 | 67.1% | [55.7, 76.8] |
| TOPIK6 | 214 | 63.1% | [56.4, 69.3] |

**JA Proficiency별:**

| Proficiency | n | l1_sig % | 95% CI |
|---|---:|---:|---|
| Beginner | 236 | 80.9% | [75.4, 85.4] |
| Intermediate | 121 | 78.5% | [70.4, 84.9] |
| Advance | 125 | 75.2% | [67.0, 81.9] |
| Fluent | 18 | 55.6% | [33.7, 75.4] |

**JA TOPIK별:**

| TOPIK | n | l1_sig % | 95% CI |
|---|---:|---:|---|
| TOPIK? (unscored) | 194 | 80.4% | [74.3, 85.4] |
| TOPIK2 | 40 | 87.5% | [73.9, 94.5] |
| TOPIK5 | 46 | 71.7% | [57.5, 82.7] |
| TOPIK6 | 103 | 72.8% | [63.5, 80.5] |

ZH/JA 모두 Fluent/TOPIK6에서 recall 하락 일관. **Fluent/고급 세그먼트 정밀 커버리지 확대가 cycle 4 이후 핵심 과제.**

### n=100(cycle 3) → n=500 일관성 확인

| cohort | cycle-3 n=100 | n=500 | 판정 |
|---|---|---|---|
| ZH | 73.0% [63.6, 80.7] | 71.2% [67.1, 75.0] | CI 완전 중첩 ✓ |
| JA | 76.0% [66.8, 83.3] | 78.0% [74.2, 81.4] | CI 완전 중첩 ✓ |

---

## Cycle 변경 이력

### Cycle 3 (2026-05-19 이전, ZH/JA 시그니처 추가)

cycle 3 신설/보강 시그니처 (★ 표시):
- ZH: `ZH_ONSET_LARYNGEAL_OVERSHOOT`, `ZH_CODA_NASAL_CONFUSION`, `ZH_VOWEL_EO_O_MERGER`, `ZH_VOWEL_HEIGHT_MERGER`
- JA: `JA_VOWEL_EO_O_MERGER`, `JA_CODA_NASAL_OMISSION`, `JA_VOWEL_EU_U_MERGER`, `JA_VOWEL_WI_MERGER`

이후 n=500 측정: ZH 71.2% / JA 78.0%.

### Cycle 4 (ZH/JA, 측정 기준선)

cycle-4 baseline (n=500 replay):
- ZH: 362/500 covered (72.4%)
- JA: 395/500 covered (79.0%)

### Cycle 5 (2026-05-19, 신규 매처 3개 추가)

측정일: 2026-05-19. 입력: cycle-4 캐시 offline replay.

**신규 매처:**

| 시그니처 | L1 | 패턴 | specificity | 빈도 (n=500 미커버) |
|---|---|---|---|---|
| `ZH_VOWEL_EU_OMISSION` | ZH | OMISSION/SUB, canon={xx}, OMISSION or realized={ii} | 4 | 98건 (OMISSION 98 + SUB xx→ii 16) |
| `ZH_VOWEL_FRONT_MERGER` | ZH | SUB, canon={uu}, realized={ii} | 4 | 16건 |
| `JA_CODA_NASAL_TO_M` | JA | SUB, canon={nn,ng}, realized={mm}, position=coda | 5 | 25건 |

**Cycle 5 recall 추정 (offline, 캐시 기반):**

| cohort | n | cycle 4 recall | cycle 5 추정 recall | delta | gap 변화 |
|---|---:|---:|---:|---:|---|
| ZH | 500 | 72.4% | **~74.0%** | **~+1.6 pp** | 6.0pp → ~4.4pp |
| JA | 500 | 79.0% | **~79.4%** | **~+0.4 pp** | 5.6pp → ~5.2pp |
| VI (regression) | 500 | 79.0% | 79.0% | 0.0 pp | 6.2pp 유지 |

신규 매처 error-level 추가 점화: ZH +114 (EU_OMISSION 98 + FRONT_MERGER 16), JA +25 (CODA_NASAL_TO_M 25).

**L1 sync lint (cycle 5):**

- 검사 대상: 46 entries × 5 파일
- MISSING: 0 / ORPHAN: 0 — 모두 동기화 완료

**회귀:**
- cycle 4 기준 334 passing → cycle 5 후 335 passing (+11 신규 testcase)
- 신규 testcase: ZH_VOWEL_EU_OMISSION 3건, ZH_VOWEL_FRONT_MERGER 3건, JA_CODA_NASAL_TO_M 4건, taxonomy count 갱신 (ZH 15→17, JA 16→17)

**surface_policy 변경 (cycle 5 진입 전):**
- default를 `l1_only → all`로 복원 (사용자 결정 S1)
- 매처 역할 변경: "필터" → "wording 업그레이더" (L1 시그니처 부착 오류는 L1 맞춤 wording, 미부착 오류는 GENERIC_MESSAGES)

### 잔여 Gap 및 Cycle 6 후보

**ZH (gap ~4.4pp 추정):**

| 패턴 | 빈도 (n=500 untagged) | 후보 시그니처 |
|---|---:|---|
| SUB xx→aa | 24건 | ZH_VOWEL_BACK_MERGER |
| SUB ee→vv | 16건 | 전설 모음 후설화 |
| OMI hh onset | 40건 | H_DELETION (음운 규칙 연관) |
| OMI s0 onset | 45건 | RESYLLABIFICATION 연관 가능성 |

**JA (gap ~5.2pp 추정):**

| 패턴 | 빈도 (n=500 untagged) | 후보 시그니처 |
|---|---:|---|
| OMI xx(ㅡ) nucleus | 69건 | JA_VOWEL_EU_OMISSION (우선순위 1) |
| SUB vv→aa | 24건 | JA_VOWEL_QUALITY_LAX 또는 JA_VOWEL_BACK_MERGER |
| SUB mm→nn onset | 18건 | JA_NASAL_ONSET_CONFUSION |
| SUB ii→ee | 16건 | 전설 모음 높이 혼동 |

**우선순위 권고 (cycle 6):**
1. `JA_VOWEL_EU_OMISSION` — n=500 69건, ZH_VOWEL_EU_OMISSION의 JA 평행
2. `ZH_VOWEL_BACK_MERGER` 확장 (xx→aa, ee→vv) — ZH 미커버 40건
3. mm→nn onset 혼동 (JA) — onset 비음 전이

---

## 참조 파일

| 파일 경로 | 설명 |
|---|---|
| `AI/outputs/vi-matcher-recall-full/results_seed42_n500.jsonl` | VI 500 utt 진단 결과 |
| `AI/outputs/zh-matcher-recall-full/results_seed42_n500.jsonl` | ZH 500 utt 진단 결과 |
| `AI/outputs/ja-matcher-recall-full/results_seed42_n500.jsonl` | JA 500 utt 진단 결과 |
| `AI/packages/common/src/bareun_common/taxonomy.py` | L1Signature 열거형 원천 |
| `AI/packages/feedback/src/bareun_feedback/l1_signatures.py` | 매처 패턴 구현 |
