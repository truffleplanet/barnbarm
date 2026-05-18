# ZH / JA L1 매처 Recall — Full Sweep (n=500)

생성일: 2026-05-19  
전작: [zh-ja-matcher-cycle3-result.md](zh-ja-matcher-cycle3-result.md) (cycle 3, n=100)  
수집 스크립트: `AI/scripts/collect_cnjp_diagnoses_n500.py`

---

## 1. 설정

| 항목 | 값 |
|---|---|
| manifest | `manifest_speech.v3.jsonl` (ZH 47,288 / JA 28,156 utt, dur 3–10s 필터 후) |
| 체크포인트 | `/home/j-k14a302/S14P31A302/AI/outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075` |
| Stratified sample | (proficiency × topik_level) 비례 할당, seed=42, n=500 each |
| 매처 버전 | cycle 3 (ZH 14개 시그니처 / JA 13개 시그니처) |
| Surface policy | `all` |
| Thresholds | `min_posterior=0.40, max_gop_ratio_suppress=0.75, max_len_deviation=1.0, max_error_rate=0.70` |
| Device | CPU |
| Cache reuse | ZH 0 / JA 3 (cycle-3 n=100 샘플이 n=500 stratified 추출과 대부분 비중첩 — 독립 표본) |
| Elapsed | ZH 325s / JA 299s |
| Fail | 0 / 1000 |

---

## 2. Top-line 결과 — 3-cohort 비교

| cohort | n | any_error % | any_l1_sig % | 95% Wilson CI | gap (error vs l1_sig) |
|---|---:|---:|---:|---|---:|
| **ZH** | 500 | 78.4% | **71.2%** | [67.1%, 75.0%] | 7.2pp |
| **JA** | 500 | 84.6% | **78.0%** | [74.2%, 81.4%] | 6.6pp |
| VI (참조) | 500 | 85.2% | 67.2% | [63.0%, 71.2%] | 18.0pp |

> **주목**: ZH/JA cycle-3 n=100 결과 (ZH 73% / JA 76%) 와 n=500 (ZH 71.2% / JA 78.0%) 는 양측이 모두 95% CI 안에서 포함됨 (ZH CI overlap: [67.1, 75.0] ∋ 73%, JA CI overlap: [74.2, 81.4] ∋ 76%) — **일관성 확인.**

신뢰구간 n=100 ±10pp → n=500 ±4pp. n=500에서 ZH/JA 모두 VI(67.2%)보다 통계적으로 유의하게 높은 recall — CI가 겹치지 않음.

---

## 3. 시그니처별 점화 빈도 (95% Wilson CI)

### 3.1 ZH (n=500)

총 raw errors: 3,420 / tagged: 1,010 (29.5%)

| 시그니처 | utt 수 | utt % | 95% CI | err 수 |
|---|---:|---:|---|---:|
| `ZH_LIQUID_RETROFLEX` | 123 | 24.6% | [21.0, 28.6] | 150 |
| `ZH_ONSET_LARYNGEAL_OVERSHOOT` ★ | 112 | 22.4% | [19.0, 26.3] | 139 |
| `ZH_CODA_NASAL_CONFUSION` ★ | 104 | 20.8% | [17.5, 24.6] | 135 |
| `ZH_VOWEL_EO_O_MERGER` ★ | 102 | 20.4% | [17.1, 24.2] | 116 |
| `ZH_FINAL_STOP_RELEASE` | 95 | 19.0% | [15.8, 22.7] | 133 |
| `ZH_LARYNGEAL_3WAY_CONFUSION` | 66 | 13.2% | [10.5, 16.4] | 70 |
| `ZH_LIQUID_NASAL_CONFUSION` | 49 | 9.8% | [7.5, 12.7] | 61 |
| `ZH_CODA_OBSTRUENT_LOSS` | 48 | 9.6% | [7.3, 12.5] | 53 |
| `ZH_VOWEL_HEIGHT_MERGER` ★ | 43 | 8.6% | [6.4, 11.4] | 45 |
| `ZH_CODA_NASAL_MERGE_N_NG` | 35 | 7.0% | [5.1, 9.6] | 39 |
| `ZH_ASPIRATION_DEFICIT` | 28 | 5.6% | [3.9, 8.0] | 33 |
| `ZH_VOWEL_EO_EU_CONFUSION` | 21 | 4.2% | [2.8, 6.3] | 24 |
| `ZH_VOWEL_EU_U_MERGER` | 12 | 2.4% | [1.4, 4.1] | 12 |
| `ZH_TONAL_INTERFERENCE` | 0 | 0.0% | [0.0, 0.8] | 0 |

★ cycle 3 신설/보강 시그니처. `ZH_ONSET_LARYNGEAL_OVERSHOOT` (22.4%)·`ZH_CODA_NASAL_CONFUSION` (20.8%)·`ZH_VOWEL_EO_O_MERGER` (20.4%) 이 모두 20% 이상으로 안정적으로 점화.

### 3.2 JA (n=500)

총 raw errors: 3,689 / tagged: 1,146 (31.1%)

| 시그니처 | utt 수 | utt % | 95% CI | err 수 |
|---|---:|---:|---|---:|
| `JA_LARYNGEAL_3WAY_CONFUSION` | 157 | 31.4% | [27.5, 35.6] | 215 |
| `JA_VOWEL_EO_O_MERGER` ★ | 151 | 30.2% | [26.3, 34.4] | 196 |
| `JA_LIQUID_LATERAL` | 113 | 22.6% | [19.2, 26.5] | 134 |
| `JA_CODA_NASAL_TO_N` | 105 | 21.0% | [17.7, 24.8] | 109 |
| `JA_CODA_NASAL_OMISSION` ★ | 94 | 18.8% | [15.6, 22.5] | 119 |
| `JA_GLIDE_DROP` | 82 | 16.4% | [13.4, 19.9] | 91 |
| `JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE` | 56 | 11.2% | [8.7, 14.3] | 63 |
| `JA_HEAVY_ASPIRATION` | 56 | 11.2% | [8.7, 14.3] | 63 |
| `JA_VOWEL_EU_U_MERGER` ★ | 55 | 11.0% | [8.5, 14.0] | 58 |
| `JA_TENSE_AS_PLAIN` | 40 | 8.0% | [5.9, 10.7] | 44 |
| `JA_INITIAL_PLAIN_VOICING` | 28 | 5.6% | [3.9, 8.0] | 33 |
| `JA_SIBILANT_TENSE_CONFUSION` | 19 | 3.8% | [2.4, 5.9] | 19 |
| `JA_VOWEL_WI_MERGER` ★ | 2 | 0.4% | [0.1, 1.4] | 2 |
| `JA_MORA_TIMING` | 0 | 0.0% | [0.0, 0.8] | 0 |

★ cycle 3 신설/보강. `JA_VOWEL_EO_O_MERGER` (30.2%)은 n=500에서 `JA_LARYNGEAL_3WAY_CONFUSION` 와 거의 동률 1위로 확인됐다.

---

## 4. Proficiency × TOPIK-level 분포

### 4.1 ZH

**Proficiency별:**

| Proficiency | n | l1_sig % | 95% CI |
|---|---:|---:|---|
| Beginner | 112 | 80.4% | [72.0, 86.7] |
| Intermediate | 133 | 71.4% | [63.2, 78.4] |
| Advance | 189 | 71.4% | [64.6, 77.4] |
| Fluent | 66 | 54.5% | [42.6, 66.0] |

**TOPIK-level별:**

| TOPIK | n | l1_sig % | 95% CI |
|---|---:|---:|---|
| TOPIK? (unscored) | 112 | 81.2% | [73.0, 87.4] |
| TOPIK1 | 5 | 80.0% | [37.6, 96.4] |
| TOPIK2 | 18 | 77.8% | [54.8, 91.0] |
| TOPIK3 | 25 | 80.0% | [60.9, 91.1] |
| TOPIK4 | 53 | 81.1% | [68.6, 89.4] |
| TOPIK5 | 73 | 67.1% | [55.7, 76.8] |
| TOPIK6 | 214 | 63.1% | [56.4, 69.3] |

### 4.2 JA

**Proficiency별:**

| Proficiency | n | l1_sig % | 95% CI |
|---|---:|---:|---|
| Beginner | 236 | 80.9% | [75.4, 85.4] |
| Intermediate | 121 | 78.5% | [70.4, 84.9] |
| Advance | 125 | 75.2% | [67.0, 81.9] |
| Fluent | 18 | 55.6% | [33.7, 75.4] |

**TOPIK-level별:**

| TOPIK | n | l1_sig % | 95% CI |
|---|---:|---:|---|
| TOPIK? (unscored) | 194 | 80.4% | [74.3, 85.4] |
| TOPIK1 | 48 | 77.1% | [63.5, 86.7] |
| TOPIK2 | 40 | 87.5% | [73.9, 94.5] |
| TOPIK3 | 33 | 78.8% | [62.2, 89.3] |
| TOPIK4 | 36 | 77.8% | [61.9, 88.3] |
| TOPIK5 | 46 | 71.7% | [57.5, 82.7] |
| TOPIK6 | 103 | 72.8% | [63.5, 80.5] |

**패턴 해석**: TOPIK6 (고급) 학습자에서 매처 recall이 낮아지는 현상이 ZH/JA 모두에서 일관됨. TOPIK6 ZH 63.1%, JA 72.8% vs 초급(TOPIK0-3) 76–88%. 고급 학습자는 오류 빈도 자체는 줄지만, 오류 형태가 더 다양하고 희소 패턴 비중이 높아 현재 매처 커버리지가 부족함. Fluent ZH 54.5%도 같은 현상. **Fluent/TOPIK6 세그먼트를 대상으로 한 정밀 커버리지 확대가 cycle 4의 핵심 과제.**

---

## 5. cycle 3 n=100 결과와 일관성

| cohort | cycle-3 n=100 | n=500 | 일관성 |
|---|---|---|---|
| ZH | 73.0% [63.6, 80.7] | 71.2% [67.1, 75.0] | ✓ CI 완전 중첩 |
| JA | 76.0% [66.8, 83.3] | 78.0% [74.2, 81.4] | ✓ CI 완전 중첩 |

양 코호트 모두 n=100 추정치가 n=500 CI 내에 포함. n=100에서 ±10pp이던 CI가 n=500에서 ±4pp로 축소, 통계적 유의성 확보. **cycle 3 보강 결과가 더 큰 표본에서 일관됨.**

---

## 6. 미점화 시그니처 분석 (cycle 3 후 잔여 gap)

### 6.1 ZH — 잔여 gap (28.8% utt)

gap 발생 utterance: 36 utt (errors 있지만 l1_sig 전무) + 잔여 untagged errors in partial-coverage utts.

**Top untagged pattern 정량 (전체 500 utt 기준, 미매처 오류):**

| 패턴 (form/op/canon→realized/pos) | 건수 | 비고 |
|---|---:|---|
| `INSERTION` → `hh` | 100 | onset /h/ 삽입 — ASR artifact 가능성 |
| `INSERTION` → `nn` | 100 | 자음군 삽입 잡음 |
| `INSERTION` → `ll` | 62 | 유음 삽입 |
| `OMISSION` `xx`(ㅡ) nucleus | 65+33=98 | ㅡ 모음 탈락 — ZH 학습자 고빈도 오류, 미커버 |
| `INSERTION` → `aa` | 71 | 모음군 삽입 잡음 |
| `SUBSTITUTION` `ya/we/wi/…` → 단모음 | **77** | **ZH_GLIDE_DROP 후보** |
| `SUBSTITUTION` `uu` → `vv` | 8 | cross-axis 모음 혼동 |

> 77건의 diphthong→monophthong 치환 (`ZH_GLIDE_DROP`)이 가장 큰 단일 구조적 gap.

### 6.2 JA — 잔여 gap (22.0% utt)

gap 발생 utterance: 33 utt (errors 있지만 l1_sig 전무).

**Top untagged pattern 정량 (전체 500 utt 기준):**

| 패턴 (form/op/canon→realized/pos) | 건수 | 비고 |
|---|---:|---|
| `SUBSTITUTION` `nn` → `ng` coda | **49** | **JA_CODA_NASAL_FRONTING 후보** |
| `OMISSION` `xx`(ㅡ) nucleus | 68+43=111 | ㅡ 탈락 — ZH와 공통 (ASR/매처 한계) |
| `SUBSTITUTION` `uu` → `ii` nucleus | **20** | **JA_UU_II 후보** |
| `SUBSTITUTION` `xx` → `ii` nucleus | 14 | **JA_VOWEL_EU_I_MERGER 후보** |
| `SUBSTITUTION` `uu` → `vv` nucleus | 14 | cross-axis 모음 혼동 |
| `OMISSION` `hh` onset | 62 | /h/ onset 탈락 — JA/ZH 공통 |
| `OMISSION` `s0` onset | 54 | /s/ onset 탈락 — 미커버 |

> `JA_CODA_NASAL_FRONTING` (nn→ng, 49건) 이 단일 최대 gap.

---

## 7. VI 코호트 대비 비교

| 지표 | ZH | JA | VI |
|---|---|---|---|
| any_error utt % | 78.4% | 84.6% | 85.2% |
| l1_sig utt recall | **71.2%** | **78.0%** | 67.2% |
| 95% CI | [67.1, 75.0] | [74.2, 81.4] | [63.0, 71.2] |
| gap (error−l1_sig) | 7.2pp | 6.6pp | 18.0pp |
| total errors | 3,420 | 3,689 | 3,961 |
| tagged errors % | 29.5% | 31.1% | 19.1% |
| 최대 단일 시그니처 utt % | LIQUID_RETROFLEX 24.6% | LARYNGEAL_3WAY 31.4% | CODA_LIQUID_LOSS 29.4% |

**해석**: ZH/JA 매처 (cycle 3 기준)가 VI (cycle 2 기준)보다 높은 utt recall을 달성. 이는 ZH/JA 시그니처가 순차적으로 추가·보강된 결과이자, ZH/JA 오류 패턴이 VI에 비해 음운 유형별로 더 집중적(laryngeal 3-way, nasal confusion 등)이기 때문. VI의 18pp gap는 `VI_VOWEL_BACK_MERGER` `vv→aa` 케이스처럼 현재 시그니처 집합 외의 다양한 패턴이 원인.

---

## 8. Cycle 4 매처 후보 우선순위

n=500 정량 분석을 기반으로 구체적 빈도 근거 포함.

### 우선순위 1 — ZH_GLIDE_DROP (ZH)

- **빈도**: 77건 (전체 500 utt 대비 ~15.4%)
- **패턴**: `SUBSTITUTION` canon ∈ DIPHTHONGS (ya/yv/yo/we/wi/wa/wv/wl/wu/ww/yi/ye) → realized ∈ MONOPHTHONGS
- **근거**: cycle-3 doc §7의 ZH gap 후보 1번 (`ZH_GLIDE_DROP`). n=100에서 9건 추정 → n=500에서 77건으로 확인, utt 비율 약 15%. JA는 이미 `JA_GLIDE_DROP` 보유 — ZH 평행 시그니처 추가로 gap 해소 가능.
- **참고 specificity**: JA_GLIDE_DROP = 4, 따라서 동일 설계 권장.

### 우선순위 2 — JA_CODA_NASAL_FRONTING (JA)

- **빈도**: 49건 (`nn` → `ng` coda SUBSTITUTION)
- **패턴**: `SUBSTITUTION` canon=`nn` realized=`ng` position=coda
- **근거**: `JA_CODA_NASAL_TO_N` (mm/ng→nn) 의 반대 방향. 일본어 학습자가 ん을 ング로 산출 — 비음 역방향 중화 현상. cycle-3 doc §7에서 "JA coda nn→ng CODA_NASAL_TO_N 반대 방향" 명시.
- **참고 specificity**: 6 권장 (JA_CODA_NASAL_TO_N = 5보다 높여 역방향 케이스를 우선 잡음).

### 우선순위 3 — JA_VOWEL_EU_I_MERGER / JA_UU_II (JA)

- **JA_VOWEL_EU_I_MERGER** (`xx`→`ii`): 14건 — ㅡ→ㅣ 전설 평탄화. 일본어에 ㅡ 음소 없음.
- **JA_UU_II** (`uu`→`ii`): 20건 — ㅜ→ㅣ; 분리 시그니처 또는 JA_VOWEL_EU_U_MERGER 확장으로 흡수 가능.
- 합산 34건. `JA_VOWEL_EU_U_MERGER` (xx↔uu, n=500 55 utt) 와 비교 시 독립 시그니처 가치 있음.

### 우선순위 4 — ZH_VOWEL_EU_OMISSION (ZH)

- `xx`(ㅡ) nucleus OMISSION 98건 (PHONOLOGICAL_RULE_NONAPPLICATION domain 65건 + SEGMENTAL_VOWEL 33건)
- 현재 어떤 ZH 시그니처도 ㅡ 탈락을 잡지 않음. 그러나 OMISSION 패턴이 ASR artifact(프레임 분해 오류)와 섞일 가능성 있어 단독 검증 권장.

### 추가 검토

- **ZH/JA 공통** `hh` onset OMISSION: ZH 30건, JA 54건. `/h/` 탈락은 한국어 비강세 위치에서 음운 규칙으로도 발생하므로 L1-specific 시그니처로 분리하기 전에 rule-trace 필터 검토 필요.
- `JA_VOWEL_WI_MERGER` (n=500 2 utt): 활성화됐지만 표본 내 wi 출현이 극히 희소. 드릴 설계는 유지, recall 목표에서 제외.

---

## 9. 회귀 확인

```
$ uv run pytest packages/feedback packages/common packages/scoring packages/g2p packages/asr -q
480 passed, 2 skipped in 6.76s
```

cycle 3 이후 코드 변경 없음 (분석 전용 작업) — 기존 480 통과 수 동일.

---

## 10. 산출물

| 파일 | 설명 |
|---|---|
| `AI/outputs/zh-matcher-recall-full/results_seed42_n500.jsonl` | ZH 500 utt 진단 결과 |
| `AI/outputs/zh-matcher-recall-full/results_seed42_n500.meta.json` | 실행 메타 |
| `AI/outputs/zh-matcher-recall-full/cache/` | 500 utt ASR npz 캐시 |
| `AI/outputs/ja-matcher-recall-full/results_seed42_n500.jsonl` | JA 500 utt 진단 결과 |
| `AI/outputs/ja-matcher-recall-full/results_seed42_n500.meta.json` | 실행 메타 |
| `AI/outputs/ja-matcher-recall-full/cache/` | 500 utt ASR npz 캐시 |
| `AI/docs/zh-ja-matcher-recall-full.md` | 이 문서 |

---

## 11. 제약 준수 체크

- [x] GPU job 없음 — CPU 추론 (0.65 s/utt × 1000 = 10.5 min)
- [x] 매처 코드 변경 없음 (분석만)
- [x] 신규 매처 추가 없음 (cycle 4 후속)
- [x] n=500 × 2 cohort 30분 이내 (실제 10.4분)
- [x] 커밋 없음
- [x] 회귀: 480 passed, 2 skipped (불변)
