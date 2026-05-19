# ZH / JA L1 Matcher — Recall Smoke (CPU, n=50 per cohort)

생성일: 2026-05-19  
실행 스크립트: `AI/scripts/collect_vi_diagnoses.py` (–l1-code / –l1-attach 인자 활용; 패치된 `_load_resampled` 가 `zip://` URI 지원).

| 측면 | 값 |
|---|---|
| 데이터 | `manifest_speech.v3.jsonl` (§§ 15 of aihub-l2-stats.md) |
| 체크포인트 | `/home/j-k14a302/S14P31A302/AI/outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075` |
| Vocab | `AI/data/dataset_build/artifacts/combined/vocab.json` (39 entries, K-SAMPA) |
| Duration filter | 3.0–10.0 s |
| Stratified sample | (proficiency × topik_level) 비례 할당, seed=42 |
| Surface policy | `all` |
| Thresholds | `min_posterior=0.40, max_gop_ratio_suppress=0.75, max_len_deviation=1.0, max_error_rate=0.70` (현 default) |
| Device | CPU |
| n | 50 per cohort (ZH / JA / VI baseline) |
| Elapsed | ZH 36 s / JA 32 s / VI 21 s |

---

## 1. Top-line utterance-level recall

| cohort | any_error % | any l1_sig % | L1-prefix l1_sig % | n_matchers (총 / 점화) |
|---|---:|---:|---:|---:|
| **ZH** | 88.0 | **70.0** | 70.0 | 12 / 10 |
| **JA** | 92.0 | **80.0** | 80.0 | 13 / 11 |
| **VI (baseline)** | 84.0 | **78.0** | 78.0 | 15 / 11 |

* `any_error`: utterance 에 ≥1 detected error (raw, pre-L1-attach).
* `any l1_sig`: utterance 에 ≥1 error 가 L1 시그니처 매칭됨.
* `L1-prefix l1_sig`: 매칭된 시그니처가 학습자 L1 prefix (`ZH_*`/`JA_*`/`VI_*`) 와 일치 (cross-cohort
  attach 없음 — 우리 매처는 enrolled L1 만 시도하므로 두 컬럼은 동일).

**해석**:
* JA recall (80%) ≈ VI baseline (78%) — JA cohort 매처 커버리지가 VI 와 동급.
* ZH recall (70%) 가 8pp 낮음 — 매처 패턴이 ZH 화자의 일부 오류 유형을 놓침.
* JA 의 `any_error` (92%) 가 가장 높음 — JA cohort 에 raw 오류가 많이 검출되지만
  매처가 잡지 못해 attach 가 80%에서 그친다 → 매처 격차가 12pp.
* ZH 는 `any_error` 88% → l1_sig 70%, 격차 18pp (가장 큼). ZH 매처 패턴이 가장 광범위 보완 여지가 있음.

---

## 2. ZH cohort 점화 분포 (utterance-level, n=50)

| 시그니처 | utt 수 | % | 총 error 수 |
|---|---:|---:|---:|
| ZH_LARYNGEAL_3WAY_CONFUSION | 18 | 36.0% | 22 |
| ZH_LIQUID_RETROFLEX | 13 | 26.0% | 14 |
| ZH_FINAL_STOP_RELEASE | 12 | 24.0% | 16 |
| ZH_LIQUID_NASAL_CONFUSION | 7 | 14.0% | 8 |
| ZH_CODA_NASAL_MERGE_N_NG | 5 | 10.0% | 5 |
| ZH_CODA_OBSTRUENT_LOSS | 4 | 8.0% | 5 |
| ZH_VOWEL_EO_EU_CONFUSION | 3 | 6.0% | 3 |
| ZH_ASPIRATION_DEFICIT | 2 | 4.0% | 2 |
| ZH_VOWEL_EU_U_MERGER | 1 | 2.0% | 1 |
| ZH_VOWEL_EO_O_MERGER | 1 | 2.0% | 1 |

**TOP 3 (ZH)**: `LARYNGEAL_3WAY_CONFUSION`, `LIQUID_RETROFLEX`, `FINAL_STOP_RELEASE`. 직관과 일치 —
- 평음/경음/격음 3-way 구분이 중국어 단계 (전탁/탁/유기) 와 매핑이 안 됨 → 표준 ZH 학습자 실수.
- 한국어 ㄹ↔ flap/retroflex/lateral 차이.
- 한국어 종성 미파(unreleased stop) 가 중국어 모국어자의 음운 직관과 충돌.

### ZH 미점화 시그니처 (2 / 12)

| 시그니처 | 가능한 원인 |
|---|---|
| ZH_CODA_NASAL_CONFUSION | 단순 종성 비음 혼동 (ㄴ↔ㅁ). n=50 표본 부족 가능성 — pronunciation-track ZH 종성 error 빈도 (29,844건) 를 고려할 때 더 큰 표본이면 점화 기대. |
| ZH_TONAL_INTERFERENCE | 직전 VI 의 `VI_TONAL_INTERFERENCE` 도 점화 안 됨 — 매처가 너무 좁은 trigger 를 사용하거나, ASR 가 tonal 흔적을 K-SAMPA 토큰화 단계에서 잃기 때문. **개선 여지 시그니처**. |

---

## 3. JA cohort 점화 분포 (utterance-level, n=50)

| 시그니처 | utt 수 | % | 총 error 수 |
|---|---:|---:|---:|
| JA_LARYNGEAL_3WAY_CONFUSION | 13 | 26.0% | 17 |
| JA_LIQUID_LATERAL | 12 | 24.0% | 14 |
| JA_VOWEL_EO_O_MERGER | 10 | 20.0% | 10 |
| JA_GLIDE_DROP | 9 | 18.0% | 12 |
| JA_CODA_NASAL_TO_N | 9 | 18.0% | 10 |
| JA_SIBILANT_TENSE_CONFUSION | 7 | 14.0% | 8 |
| JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE | 7 | 14.0% | 10 |
| JA_HEAVY_ASPIRATION | 5 | 10.0% | 5 |
| JA_VOWEL_EU_U_MERGER | 4 | 8.0% | 4 |
| JA_INITIAL_PLAIN_VOICING | 4 | 8.0% | 4 |
| JA_TENSE_AS_PLAIN | 2 | 4.0% | 2 |

**TOP 3 (JA)**: `LARYNGEAL_3WAY_CONFUSION`, `LIQUID_LATERAL`, `VOWEL_EO_O_MERGER`. 일본어 학습자 표준 픽처:
- 한국어 평/경/격 음 3-way 구분 (일본어는 [k]/[g], 청음/탁음 2-way).
- ら 행 → 한국어 ㄹ flap/lateral 변별.
- 한국어 ㅓ↔ㅗ → 일본어 단모음 [o] 와 충돌.

### JA 미점화 시그니처 (2 / 13)

| 시그니처 | 가능한 원인 |
|---|---|
| JA_MORA_TIMING | 모라 기반 timing 의 misalignment 매처. 시간 정렬 데이터가 없으면 점화 어렵고, 현 매처는 phoneme duration 만 쓰는 단순 길이 비교. **개선 여지 — duration model 필요**. |
| JA_VOWEL_WI_MERGER | ㅟ → ㅣ 단순 단일 패턴. 50-utt 무작위 표본에 ㅟ 출현 빈도 자체가 낮을 가능성 — sampling bias. |

---

## 4. VI cohort baseline (n=50, 동일 seed, 동일 manifest v3 슬라이스)

| 시그니처 | utt 수 | % | 총 error 수 |
|---|---:|---:|---:|
| VI_ONSET_LARYNGEAL_OVERSHOOT | 19 | 38.0% | 24 |
| VI_CODA_LIQUID_LOSS | 18 | 36.0% | 21 |
| VI_DIPHTHONG_SIMPLIFICATION | 16 | 32.0% | 16 |
| VI_VOWEL_BACK_MERGER | 11 | 22.0% | 17 |
| VI_ASPIRATION_DEFICIT | 8 | 16.0% | 8 |
| VI_CODA_NASAL_MERGER | 7 | 14.0% | 10 |
| VI_VOWEL_HEIGHT_MERGER | 6 | 12.0% | 6 |
| VI_TENSE_CONSONANT_FAILURE | 6 | 12.0% | 6 |
| VI_INITIAL_PLAIN_VOICED | 5 | 10.0% | 5 |
| VI_CODA_OBSTRUENT_GLOTTAL | 3 | 6.0% | 3 |
| VI_SIBILANT_FRICATIVE_FAILURE | 2 | 4.0% | 2 |

### VI 미점화 시그니처 (4 / 15)

* `VI_DIPHTHONG_UI_FAILURE` — ㅢ 단일 패턴, 표본 빈도 낮음.
* `VI_NORTHERN_R_FRICATIVE` — 북부 베트남어 화자 특이 패턴. cohort 의 지역 분포에 따라 sparse.
* `VI_TONAL_INTERFERENCE` — 위 ZH 와 동일 진단 — tonal residual 검출 어려움.
* `VI_VOWEL_QUALITY_LAX` — 광범위 모음 lax 패턴, 매처 specificity 부족 가능성.

---

## 5. 세 cohort 시그니처 점화율 종합 표

| L1 | matchers 총 | 점화 | 미점화 | utt recall % | 가장 자주 점화 (% utt) |
|---|---:|---:|---:|---:|---|
| ZH | 12 | 10 | 2 | 70.0 | LARYNGEAL_3WAY_CONFUSION 36% |
| JA | 13 | 11 | 2 | 80.0 | LARYNGEAL_3WAY_CONFUSION 26% |
| VI | 15 | 11 | 4 | 78.0 | ONSET_LARYNGEAL_OVERSHOOT 38% |

* 세 cohort 모두 `LARYNGEAL_3WAY` / `LARYNGEAL_OVERSHOOT` 계열이 1위 — **한국어 평음/경음/격음 3-way 구분이 모든 L1 학습자에 어려운 공통 영역**. 이 cluster 의 매처 quality 가 시스템 전체 recall 에 가장 큰 영향.
* JA 미점화 2개 중 `JA_MORA_TIMING` 은 매처 자체의 timing-feature 의존 → 진단 파이프라인에 phoneme duration 차이 enrichment 필요. **다음 사이클 후속 점검 권고**.
* ZH 미점화 2개 (`CODA_NASAL_CONFUSION`, `TONAL_INTERFERENCE`) 는 표본 크기 + 매처 trigger 폭의 함수.

---

## 6. Sampling caveats

* **n=50** 은 통계적 신뢰구간이 넓다 — Wilson 95% CI 로 recall 70% (ZH) 의 ±13.5pp, recall 80% (JA) 의 ±11.5pp.
* 직전 VI 사이클 (`사이클 N-1`) 의 79% recall 주장과 이번 VI n=50 의 78% 는 통계적으로 구별 안 됨.
* duration filter (3–10 s) 가 짧은 발화 (JA 25.9% <5s) 의 일부를 잘라냄. 좁은 분포 → 매처 trigger 조건이 다른 길이대에서 다르게 동작 가능.

후속 사이클에서 **n=200 per cohort** 로 확대 시 신뢰구간을 ±6pp 수준으로 좁힐 수 있음 — `collect_vi_diagnoses.py --n 200 --l1-code ZH/JA` 그대로 가능 (CPU 시간 ZH/JA 각각 ~10 min 예상).

---

## 7. 매처 개선 후보 (사이클 N+1 이후 작업)

| 우선순위 | 시그니처 | 개선 방향 | 상태 |
|---|---|---|---|
| P1 | `JA_MORA_TIMING` | duration alignment feature 추가, GOP 가 timing residual 활용 | P2 deferred (prosody) |
| P1 | `ZH_TONAL_INTERFERENCE` / `VI_TONAL_INTERFERENCE` | tonal 흔적 검출 (피치 contour feature) — 현 매처는 phoneme-only | P2 deferred (prosody) |
| ~~P2~~ | ~~`ZH_CODA_NASAL_CONFUSION`~~ | ~~trigger 폭 검토~~ | **✅ cycle 3 완료 — OMISSION 추가** |
| ~~P2~~ | ~~`JA_VOWEL_WI_MERGER`~~ | ~~sampling vs 매처 문제 분리~~ | **✅ cycle 3 완료 — realized 후보 확대 + OMISSION** |
| P3 | `VI_VOWEL_QUALITY_LAX` | specificity 낮음 의심 — 별도 진단 후 trigger 조정 | 미진행 |

→ cycle 3 결과: [`zh-ja-matcher-cycle3-result.md`](zh-ja-matcher-cycle3-result.md)

---

## 8. 산출물

* `AI/outputs/zh-matcher-recall-smoke/results_seed42_n50.jsonl` (+ `.meta.json`, cache/)
* `AI/outputs/ja-matcher-recall-smoke/results_seed42_n50.jsonl` (+ `.meta.json`, cache/)
* `AI/outputs/vi-matcher-recall-smoke-n50/results_seed42_n50.jsonl` (+ `.meta.json`, cache/)
* `/tmp/zhja_recall.json` (분석 dump — 임시)

---

## 9. 시나리오 큐레이션 SQL V7 권고 (후속 사이클, **코드 변경 없음**)

현 시점 `V5__backfill_conversation_dataset_l1_metadata.sql` 의 `target_l1` 백필:
- VI: 다수
- ZH (CHINA): **5 rows**
- JA (JAPAN): **2 rows**

이번 사이클로 v3 manifest (ZH 72K, JA 43K utt) + matcher recall smoke 결과 가 확보됨.
다음 V7 SQL 작성 시 다음 시드를 적극 활용 권고:

**ZH 시나리오 백필 시드**:
- TOP 매처가 점화한 ZH cohort 의 prompt 빈도 분석 → 자주 등장하는 단어/어절 추출.
- 예: `ZH_LARYNGEAL_3WAY_CONFUSION` (36% 점화) 가 발생한 utt 의 prompt 들에서 평음/경음/격음 페어가 자주 등장하는 어절 (예: '가다 / 까다 / 카다', '바보 / 빠보 / 파보' 같은 구분).
- pronunciation-track v2 의 ZH error_tags TOP (종성 29,844 / 초성 22,815 / 모음오류 12,422) 도 cohort-prior 로 활용.

**JA 시나리오 백필 시드**:
- `JA_GLIDE_DROP` (18% 점화) — ㅑ/ㅛ/ㅠ 가 포함된 어절 (예: '학교', '소년', '유리').
- `JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE` (14% 점화) — 종성 후 자모 첨가 ('컵', '책', '꽃', '약').

목표: V7 에서 ZH target ≥ 15 rows / JA target ≥ 15 rows. **이번 사이클 코드 변경 안 함**, 다음 BE 사이클에서 SQL 작성.
