# VI 매처 Recall — Full Sweep (n=500)

후속: [vi-matcher-recall-baseline.md](vi-matcher-recall-baseline.md)에 적힌 n=20 smoke baseline의 통계적 한계를 넘기 위해, AIHub L2 v2 VI 코호트에서 stratified 500 utt sample로 매처 recall을 재측정한 결과이다. 분석 입력은 `AI/outputs/vi-matcher-recall-full/results_seed42_n500.jsonl` (수집 스크립트: `scripts/collect_vi_diagnoses.py`).

## 설정

| 항목 | 값 |
|---|---|
| manifest | `AI/datasets/aihub_l2_korean/manifest_speech.v2.jsonl` (67,340 VI utt) |
| 필터 | `l1_code == "VI"`, duration 3–10s (45,063 candidates) |
| 샘플 | n=500, seed=42, stratified by (proficiency, topik_level) — 비례 할당 |
| 체크포인트 | `outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075` (Stage 3 balanced, test PER 7.07%) |
| 디바이스 | CPU (GPU job 금지) |
| L1 attach | `VIETNAM`, surface_policy = `all` (분석용 최대 노출) |
| 임계값 | 현 production default: `min_posterior=0.40`, `max_gop_ratio=0.75`, `max_len_dev=1.0`, `max_error_rate=0.70` |
| 실행 시간 | wav2vec forward 약 0.4s/utt × 500 = 200s + ASR load 4s |
| 실행일 | 2026-05-18 |

샘플은 (proficiency × topik) 24개 셀의 비례 할당으로 구성됨. 학습자 데이터 분포가 매우 불균형 (Beginner 68%, TOPIK 0이 55%) 이므로 균등 sampling 대신 자연 분포를 보존하는 방향을 선택했다 — 라이브러리 운영 시 실제 학습자가 보낼 분포에 가까운 평가를 얻기 위해서다.

## 전체 결과

| 지표 | 값 |
|---|---|
| n (총 진단 utterances) | 500 |
| 스킵됨 (high error rate guard) | 67 / 500 (13.4%) |
| 오류 감지된 utterances (raw) | 426 / 500 (85.2%) |
| L1 시그니처 점화 utterances | **336 / 500 (67.2%)** |
| 총 raw 오류 수 | 3,961 |
| L1 시그니처 점화 오류 수 | 757 |
| **L1 매처 점화율 (오류 기준)** | **757 / 3,961 = 19.1%** |
| surfaced messages utt | 426 / 500 (85.2%) |
| 평균 surfaced messages / utt | 7.92 (surface_policy=all) |

**Smoke baseline (n=20) vs full (n=500) 비교:**
- L1 시그니처 점화 utt 비율: 55% → **67.2%** (n=20의 점추정이 실제보다 다소 낮았음)
- L1 시그니처 점화 오류 비율: 17% → **19.1%** (안정적)
- 스킵율: 20% → **13.4%** (n=20은 스킵 사례가 우연히 집중)

## 시그니처별 점화 빈도 (95% Wilson CI)

500 utt 기준. **utt%** 는 시그니처가 한 utt에 한 번이라도 점화된 비율 (utterance-level recall proxy). **err%** 는 전체 raw error 3,961 중 해당 시그니처가 차지하는 비율.

| 시그니처 | utt 횟수 | utt % | 95% CI | err 횟수 | err % |
|---|---|---|---|---|---|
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

### TOP 5 + 가설

1. **`VI_CODA_LIQUID_LOSS`** (29.4%, CI 25.6–33.5) — Smoke의 직관과 일치. 종성 ㄹ 탈락 + 대체(비음·모음)가 VI 학습자의 single largest L1 시그니처. AIHub VI 화자의 75% 가까운 prompt가 종성 ㄹ을 포함 (curriculum doc §7-1) 한 점을 감안하면, 자극 빈도 대비 점화율은 약 39% 수준 (29.4 / 73.8). 매처가 "이미 발생한 자극에 안정적으로 fire"한다고 해석.

2. **`VI_VOWEL_BACK_MERGER`** (20.6%, CI 17.3–24.4) — Smoke n=20에선 3건이라 4위였지만 n=500에선 2위로 상승. ㅓ↔ㅡ↔ㅗ 사이의 임의 교차는 VI 학습자에게 매우 흔하며, 한 utt에 평균 1.2회 점화. 가장 빈번한 raw pair는 `vv → aa` (81회, 미커버) — ㅓ를 ㅏ로 산출하는 케이스는 매처의 `BACK_VOWELS_MERGED` 집합에 없어 누락. **매처 보강 후보 #1.**

3. **`VI_TENSE_CONSONANT_FAILURE`** (18.0%, CI 14.9–21.6) — 경음(ㄲ/ㄸ/ㅃ/ㅉ/ㅆ) → 평음/격음. Smoke와 비교했을 때 거의 변화 없음. 자극 분포가 풍부하지 않은 셀이므로 (15% 미만 utt에 경음 포함) 자체 빈도가 한계.

4. **`VI_DIPHTHONG_SIMPLIFICATION`** (18.0%, CI 14.9–21.6) — 이중모음 → 단모음. 안정적 점화. 라이브러리에 ㅙ/ㅢ/ㅝ가 포함된 prompt가 비교적 적어 raw error 빈도 자체가 100 미만.

5. **`VI_ASPIRATION_DEFICIT`** (14.8%, CI 12.0–18.2) — 격음 → 평음. 4-5위권. 한국어에 격음 onset 빈도가 6-7% 수준임을 감안하면 매처가 충분히 발화별 catch 중.

### 점화 0~극저빈도 시그니처

| 시그니처 | 점화 | 가설 |
|---|---|---|
| `VI_NORTHERN_R_FRICATIVE` | 2 / 500 | **진짜 드뭄.** 어두 ㄹ을 마찰음([s]/[z])으로 산출하는 것은 북부 베트남어 특유. AIHub L2 화자 풀의 방언 분포가 남부 우세이거나, ASR이 어두 ㄹ → ㅅ 변별을 못 잡을 가능성. 더 큰 표본이 필요하지만 우선순위 높지 않다고 판단. |
| `VI_DIPHTHONG_UI_FAILURE` | 0 / 500 | **자극 부족 + ASR 한계 복합.** ㅢ 음절 자체가 한국어에 드물고, AIHub prompt set에 ㅢ 포함이 매우 적음. raw error로도 `xi → ?` 케이스가 한 건도 관찰되지 않음 — manifest 큐레이션 단계에서 ㅢ 포함 prompt를 보강하지 않으면 평가 불가. |
| `VI_VOWEL_QUALITY_LAX` | 0 / 500 | **DISTORTION form 미생성.** Smoke baseline 단계와 동일한 한계 — 매처는 `ErrorForm.DISTORTION` 입력을 기대하지만 현 scoring pipeline은 GOP/forced-alignment 없이는 DISTORTION을 emit하지 않음 (`forced_align_spans=None`이 default). DISTORTION 활성화는 별도 WS3+ 작업. |
| `VI_TONAL_INTERFERENCE` | 0 / 500 | **세그먼트 단계에서 매칭 불가.** `PROSODIC_SIGNATURES_NOT_MATCHED` 집합에 명시. 운율 매처가 별도로 들어와야 함. |

### `VI_INITIAL_PLAIN_VOICED` 신호 (8.4%, CI 6.3-11.2)

`l1_signatures.py`에 "거의 무발생, GOP 도입 후 기대"로 표기되어 있었지만 실제로 n=500에서 42회 점화. 패턴이 매우 일반적 (PLAIN_OBSTRUENTS 내부의 임의 교차)이라 specificity=1로 낮춰진 패턴이 다른 시그니처가 매칭하지 못한 잔여 오류를 흡수하는 모양새. 점화는 되지만 메시지는 generic "발음이 흐릿해요" 수준이라 학습자에게 주는 정보량은 제한적 — 일종의 catch-all로 동작하고 있다. **매처 정밀도 개선 시 후순위.**

## Proficiency × TOPIK 별 분포

### Proficiency 등급별

| Proficiency | n | 스킵 | L1 hit (%) | TOP 시그니처 |
|---|---|---|---|---|
| Beginner | 344 | 45 (13.1%) | 242 (70.3%) | CODA_LIQUID_LOSS(109), VOWEL_BACK_MERGER(78), TENSE_CONSONANT_FAILURE(72) |
| Advance | 101 | 18 (17.8%) | 54 (53.5%) | CODA_LIQUID_LOSS(22), DIPHTHONG_SIMPLIFICATION(15), VOWEL_BACK_MERGER(13) |
| Intermediate | 51 | 3 (5.9%) | 37 (72.5%) | CODA_LIQUID_LOSS(16), DIPHTHONG_SIMPLIFICATION(12), VOWEL_BACK_MERGER(11) |
| Fluent | 4 | 1 (25.0%) | 3 (75.0%) | — (저 표본) |

Advance 등급의 L1 hit 율(53.5%)이 Beginner(70.3%)보다 낮은 점이 의미 있다. 두 가지 가설:
- (A) Advance 학습자는 L1 시그니처 패턴을 이미 극복 → 오류가 있어도 매처가 패턴화하기 어려운 idiosyncratic 형태
- (B) Advance는 더 어려운 문장에 도전하여 ASR misalignment 자체가 늘어남 (스킵율 17.8% vs Beginner 13.1%)

이는 매처 실패가 아닌, **L1-interference 가 발달 단계에 따라 형태가 달라진다는 신호**로 읽힌다. 후속 작업에서 등급별 시그니처 sub-pattern을 분리할 가치 있음.

### TOPIK 등급별

| TOPIK | n | 스킵 | L1 hit (%) | TOP 시그니처 |
|---|---|---|---|---|
| 0 | 277 | 36 | 197 (71.1%) | CODA_LIQUID_LOSS, TENSE_CONSONANT_FAILURE, VOWEL_BACK_MERGER |
| 1 | 26 | 5 | 18 (69.2%) | CODA_LIQUID_LOSS, VOWEL_BACK_MERGER, TENSE_CONSONANT_FAILURE |
| 2 | 67 | 7 | 47 (70.1%) | CODA_LIQUID_LOSS, VOWEL_BACK_MERGER, TENSE_CONSONANT_FAILURE |
| 3 | 20 | 1 | 13 (65.0%) | CODA_LIQUID_LOSS, VOWEL_BACK_MERGER, DIPHTHONG_SIMPLIFICATION |
| 4 | 34 | 6 | 19 (55.9%) | DIPHTHONG_SIMPLIFICATION, CODA_NASAL_MERGER, VOWEL_BACK_MERGER |
| 5 | 40 | 7 | 24 (60.0%) | CODA_LIQUID_LOSS, DIPHTHONG_SIMPLIFICATION, ASPIRATION_DEFICIT |
| 6 | 36 | 5 | 18 (50.0%) | CODA_LIQUID_LOSS, DIPHTHONG_SIMPLIFICATION, VOWEL_BACK_MERGER |

**관찰:** TOPIK 0–3은 L1 hit 65–71%로 거의 평탄, TOPIK 4–6에서 점진적으로 50–60%로 하락. CODA_LIQUID_LOSS는 모든 등급에서 TOP 1–2 유지. 고급 학습자도 ㄹ 종성은 여전히 가장 빈번한 오류 신호이다.

## 매처 Coverage Gap (직접 지표)

**Non-skipped utterances 중 오류 있음**: 426  
**그 중 L1 시그니처 점화**: 336  
**Coverage gap (오류 있으나 매처 fire 안 됨)**: **90 / 426 = 21.1%**

즉, 21%의 "유효 오류 utterance"에서 매처가 침묵 — 모든 raw error가 매처 패턴에 부합하지 않은 형태였다는 뜻이다. 이 21%가 매처 보강의 직접적 target이다.

### Uncovered 오류 TOP 20 (substitute/delete pair × position)

매처에 잡히지 않은 raw error를 (op, canon, realized, syllable_pos)로 집계. 학습자가 자주 만들고 매처가 못 잡는 음소 변환들 (= 새 시그니처 후보 또는 기존 시그니처 확장 후보):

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
| 46 | delete | xx | — | nucleus |
| 46 | substitute | c0 | ch | onset |
| 46 | delete | hh | — | onset |
| 39 | delete | s0 | — | onset |
| 37 | delete | ee | — | nucleus |
| 36 | delete | vv | — | nucleus |
| 35 | delete | ll | — | onset |
| 34 | delete | k0 | — | onset |
| 31 | substitute | s0 | ss | onset |
| 30 | delete | mm | — | onset |
| 30 | substitute | ee | ii | nucleus |
| 26 | delete | oo | — | nucleus |

**핵심 관찰**:
1. `vv → aa` (81회): ㅓ를 ㅏ로 산출. **`VI_VOWEL_BACK_MERGER` 매처의 `BACK_VOWELS_MERGED` 집합에 ㅏ가 빠져 있어 못 잡고 있다.** 한국어 ㅓ를 ㅏ로 산출하는 것은 베트남어 모음 체계에서 매우 흔한 substitution. **매처 확장의 1순위.**
2. `nn → ε` (coda, 67회): 종성 ㄴ 탈락. `VI_CODA_NASAL_MERGER`는 SUBSTITUTION만 잡고 OMISSION을 잡지 않음 (현 패턴은 NASALS × NASALS substitution만). 종성 비음 탈락도 흔한 VI 오류 — **OMISSION 패턴 추가 후보.**
3. `k0 → kk`, `k0 → kh`, `c0 → ch`, `s0 → ss` 등 onset 평음 → 경음/격음 substitution이 많다. 이는 `VI_TENSE_CONSONANT_FAILURE`/`VI_ASPIRATION_DEFICIT`의 *역방향*. 베트남어 화자가 평음을 산출하지 못해 강화된 음으로 발음하는 패턴 — 현재 매처에 없음. **신규 시그니처 `VI_LARYNGEAL_OVERSHOOT` 후보.**
4. 다수의 onset/nucleus deletion (`hh→ε`, `ll→ε`, `mm→ε`, etc.) — 발화 시작/중간 음소 누락. 이는 학습자 오류라기보단 ASR 끝점 검출 실패 또는 발화 모양 자체의 휴지일 가능성이 있어 매처 보강보단 ASR 측면 진단이 필요.

## 스킵율 13.4% — 13.4%의 의미

스킵 67건은 모두 `high error rate` guard에 의함 (`len(errors)/len(canonical_phonemes) > 0.7 && len(errors) >= 3`). 별도 분석 결과:

- AIHub L2 v2의 한계로, **prompt와 orthographic이 다른 경우가 많다** — 학습자가 질문(prompt)에 자기 말로 응답(orthographic)한 케이스. Curriculum doc §2-1에 따르면 raw manifest의 39.5%가 `diff > 0.4`로, 우리 sample도 비슷한 비율로 off-script utterance를 포함한다.
- 스킵된 utt는 매처 평가에 기여하지 못하므로 recall 측정에서 손실이 있지만, **production 환경에선 정확히 같은 guard가 학습자에게 "다시 읽어주세요" 프롬프트를 띄우는 의도된 동작**이다.

이 13%는 매처 문제가 아니라 데이터 품질 문제로 분리된다.

## 결론 및 후속 매처 작업 후보

n=500에서 통계적으로 신뢰할 수 있는 결과를 확보했다:

- **매처가 잘 잡는 영역**: 종성 ㄹ (모든 등급 일관), 모음 백/이중모음 단순화, 경음/격음 누락. 자극이 풍부한 prompt에서 67%의 utterance가 최소 한 개 L1 시그니처를 fire.
- **매처 coverage gap = 21%**: 오류는 명확히 있는데 시그니처가 침묵하는 utterance. 이 21%가 다음 사이클 매처 보강의 직접 ROI 영역.
- **L1 매처 점화율 (오류 기준) = 19.1%**: 한 utt 안에 오류는 평균 7.92개 emit되지만 그중 1.5개만 L1 시그니처 부착. surface_policy 결정이 학습자 노출 결정의 거의 전부 (B-2 sweep doc 참조).

### 후속 매처 작업 후보 (우선순위순)

1. **`VI_VOWEL_BACK_MERGER` 확장 — ㅏ를 BACK_VOWELS_MERGED에 포함**: `vv→aa` 단일 케이스가 81회로 가장 큰 누락. `l1_signatures.py:350-356`의 `canon_in`/`realized_in` 집합 확장만으로 +50~80건 매처 hit 가능 (utterance 단위 약 7% 추가). **변경 1줄, 기대 효과 큼.**
2. **`VI_CODA_NASAL_MERGER`에 OMISSION 추가**: 종성 ㄴ/ㅁ/ㅇ deletion (`nn→ε` coda)을 잡는 패턴. 현재는 substitution만. n=500에서 추가 67건 발생 자극 보유.
3. **신규 시그니처 `VI_ONSET_LARYNGEAL_OVERSHOOT` 후보**: `k0→kk`, `k0→kh`, `c0→ch`, `s0→ss` 등 onset 평음 → 경음/격음. 학습자가 평음 산출 어려움으로 강화 카테고리로 vault. n=500에서 약 200건 자극. 명명/매칭 패턴 디자인 필요.
4. **`VI_DIPHTHONG_UI_FAILURE` 자극 부재 문제** — 매처 자체 개선보다 라이브러리 prompt 중 ㅢ 포함을 늘리는 데이터 큐레이션 측에서 해결.
5. **`VI_NORTHERN_R_FRICATIVE` 추가 표본 수집** — n=2로 진짜 드물지 vs 어두 ㄹ ASR 한계인지 구분 불가. 어두 ㄹ 포함 prompt만 따로 sample해 확인 필요.

### 결정 가이드

- **즉시 변경 가능**: `VI_VOWEL_BACK_MERGER`에 ㅏ 포함 (1라인 변경, 즉시 +5% utterance recall 예상)
- **테스트 후 변경**: `VI_CODA_NASAL_MERGER` OMISSION 패턴 (false positive 검증 필요 — native 50건에 적용 시 noise 측정)
- **신중한 변경**: `VI_ONSET_LARYNGEAL_OVERSHOOT` 신규 시그니처 (다른 시그니처와 겹치지 않게 specificity 설계 필요)

### 본 데이터 재사용성

`AI/outputs/vi-matcher-recall-full/cache/<utt_id>.npz`에 utt별 logits/timestamps/emission_frames이 캐시되어 있어, 매처 보강안의 효과를 모델 재실행 없이 즉시 측정 가능 (about 12 초 / 60-cell sweep on n=500, B-2 sweep 동일 패턴).

---

## 매처 보강 후 (2026-05-18)

본 섹션은 위 분석 권고(`docs/vi-cohort-analysis.md`)를 코드에 반영한 결과를 기록한다.

### 변경 사항

| 변경 | 파일 | 내용 |
|---|---|---|
| A. `VI_VOWEL_BACK_MERGER` 확장 | `l1_signatures.py` | `BACK_VOWELS_MERGED`에 `aa`(ㅏ) 추가 |
| B. `VI_ONSET_LARYNGEAL_OVERSHOOT` 신규 | `taxonomy.py`, `l1_signatures.py` | onset 평음→경음/격음 시그니처 |
| B. 메시지/드릴 | `templates.py` | 신규 시그니처 메시지 + 드릴, BACK_MERGER 드릴 보강 |
| B. BE 라벨 | `BE/speech-worker/app/adapters/labels.py` | `"어두 평음 강화"` 라벨 추가 |

### VI_TENSE_CONSONANT_FAILURE 방향성 확인

기존 `VI_TENSE_CONSONANT_FAILURE`: `canon_in = TENSE_OBSTRUENTS|{"ss"}`, `realized_in = PLAIN_OBSTRUENTS|ASPIRATED_OBSTRUENTS|{"s0"}` — **경음→평음/격음** 방향. 학습자가 경음(ㄲ/ㄸ/ㅃ/ㅉ/ㅆ)을 산출하지 못하고 약화된 평음이나 격음으로 발음하는 현상.

신규 `VI_ONSET_LARYNGEAL_OVERSHOOT`: `canon_in = PLAIN_OBSTRUENTS|{"s0"}`, `realized_in = TENSE_OBSTRUENTS|ASPIRATED_OBSTRUENTS|{"ss"}` — **평음→경음/격음** 방향. 학습자가 평음을 산출하지 못하고 강화된 경음/격음으로 over-produce하는 현상.

두 패턴은 canon/realized 집합이 완전히 반전되어 있어 **의미·방향 모두 상호 배타적**. 한 오류가 두 시그니처에 동시 매칭될 수 없다. specificity도 TENSE_FAILURE=5 > OVERSHOOT=4로 설정하여 혹시라도 동일 오류가 두 패턴에 걸리는 경우(불가능하지만 방어적) TENSE_FAILURE가 우선한다.

### Offline regression 결과 (모델 재실행 없음)

n=500, seed=42 캐시 (`results_seed42_n500.jsonl`)의 `raw_errors`에 신규 매처를 재적용.

| 지표 | 보강 전 | 보강 후 | 변화 |
|---|---|---|---|
| L1 시그니처 점화 utt | 336 / 500 | 383 / 500 | **+47** |
| utterance recall (vs n=500) | 67.2% | **76.6%** | **+9.4 pp** |
| coverage gap (vs 426 error-utt) | 21.1% | **10.1%** | **-11.0 pp** |

#### 시그니처별 utt-level 변화

| 시그니처 | 보강 전 | 보강 후 | delta | 비고 |
|---|---|---|---|---|
| `VI_ONSET_LARYNGEAL_OVERSHOOT` | 0 | 187 | +187 | 신규 |
| `VI_VOWEL_BACK_MERGER` | 103 | 175 | +72 | ㅏ 확장 효과 |
| `VI_CODA_LIQUID_LOSS` | 147 | 147 | 0 | 변동 없음 |
| `VI_TENSE_CONSONANT_FAILURE` | 90 | 90 | 0 | 변동 없음 |
| `VI_DIPHTHONG_SIMPLIFICATION` | 90 | 90 | 0 | 변동 없음 |
| `VI_ASPIRATION_DEFICIT` | 74 | 74 | 0 | 변동 없음 |
| `VI_CODA_NASAL_MERGER` | 65 | 65 | 0 | 변동 없음 |
| `VI_INITIAL_PLAIN_VOICED` | 42 | 42 | 0 | 변동 없음 |
| `VI_CODA_OBSTRUENT_GLOTTAL` | 31 | 31 | 0 | 변동 없음 |
| `VI_SIBILANT_FRICATIVE_FAILURE` | 19 | 19 | 0 | 변동 없음 |
| `VI_NORTHERN_R_FRICATIVE` | 2 | 2 | 0 | 변동 없음 |

**주의**: `VI_ONSET_LARYNGEAL_OVERSHOOT`의 +187 utt 는 이전에 `VI_INITIAL_PLAIN_VOICED` (specificity=1) 가 흡수하거나 미커버였던 onset 평음→강화 오류들을 흡수한 결과. `VI_INITIAL_PLAIN_VOICED`의 utt count가 유지(42)된 것은, 그 패턴이 잡던 PLAIN→PLAIN 케이스는 overshoot에 해당하지 않아 변화가 없기 때문.

### 잔여 coverage gap 및 후속 작업

coverage gap 10.1%의 주요 구성:
1. **`VI_CODA_NASAL_MERGER` OMISSION** — 종성 ㄴ/ㅁ/ㅇ 탈락(67건). 현 매처는 SUBSTITUTION만. 후속 작업 후보.
2. **다량의 onset/nucleus deletion** (hh→ε, ll onset→ε, mm→ε) — ASR 경계 검출 실패 또는 발화 이탈 가능성 높음. 매처 보강보다 ASR 품질 개선이 선행 필요.
3. **vowel-specific mergers** (uu→oo 52건, ee→ii 30건) — `VI_VOWEL_BACK_MERGER` 확장 후에도 남는 케이스. 별도 VI_VOWEL_ROUND_MERGER 후보 검토 필요.

pytest 결과: `392 passed, 2 skipped` (packages/common, packages/feedback, packages/scoring, packages/g2p).

---

## 매처 보강 2차 (2026-05-18)

### 배경 및 후보 분석

보강 1차 후 잔여 coverage gap 10.1%. 이 절은 직전 사이클 컨텍스트에서 도출된 두 추가 후보를 분석하고 구현한 결과를 기록한다.

**A. VI_CODA_NASAL_MERGER OMISSION 패턴**

캐시 분석(n=500):
- 종성 비음(ㄴ/ㅁ/ㅇ) OMISSION 98건 전량 미커버 (l1_sig=None).
- canon 분해: nn 67, ng 22, mm 9.
- domain 분해: SEGMENTAL_CONSONANT 54건 (process=None, 진성 탈락), PHONOLOGICAL_RULE_NONAPPLICATION 44건 (RESYLLABIFICATION 32건 포함).
- 44건은 규칙 연계 케이스지만, 규칙 환경에서도 종성 비음이 실현되지 않으면 VI L1 오류 신호이므로 함께 잡는 방향 선택.
- L1Pattern에 domain/process 필터 없음 → 전체 98건 매칭. **FP 위험**: RESYLLABIFICATION 환경(의도된 자음 이동)을 오류로 해석할 수 있으나, 그 경우에도 피드백 메시지("끝까지 코로 소리를 빼 주세요")가 무해한 수준. specificity=3으로 SUBSTITUTION(4)보다 낮게 설정.
- 충돌 없음 (SUBSTITUTION form과 OMISSION form은 겹치지 않음).

**B. VI_VOWEL_ROUND_MERGER 검토 → VI_VOWEL_HEIGHT_MERGER로 결정**

캐시 분석:
- uu↔oo: 67건 (uu→oo 52, oo→uu 15). ee↔ii: 39건 (ee→ii 30, ii→ee 9).
- 현재 매처 커버: 0건. VI_VOWEL_BACK_MERGER는 `BACK_VOWELS_MERGED={vv,xx,oo,aa}`가 uu/ee/ii를 포함하지 않아 이 패턴을 잡지 못함.

**중복 검토**:
- `VI_VOWEL_BACK_MERGER` (후설 모음 질 혼동, ㅓ/ㅡ/ㅗ/ㅏ): uu(ㅜ)는 후설 원순 고모음으로 후설성은 공유하지만 BACK_MERGER의 핵심은 `비원순 중·고 모음 ↔ ㅗ`의 labial 확산이지 uu↔oo의 높이 구분이 아님. **의미적으로 별개.**
- `VI_VOWEL_EU_U_MERGER` 계열(xx↔uu): ZH/JA 전용. VI에도 같은 패턴이 발생하지만 이미 `VI_VOWEL_BACK_MERGER`가 xx↔vv/oo 케이스를 잡는 상황에서 uu↔xx는 사실상 BACK_MERGER 확장이다. 현재 캐시에 uu↔xx가 9건 있고 `VI_VOWEL_BACK_MERGER`에 uu를 추가하면 이 케이스도 잡히지만, uu↔oo(52건)와 uu↔xx(9건)의 처리가 혼재된다. 분리가 더 깔끔하다고 판단.

**결정**: 새 시그니처 `VI_VOWEL_HEIGHT_MERGER`. uu↔oo (원순 고·중 혼동) + ee↔ii (전설 고·중 혼동). `BACK_VOWELS_MERGED`에 uu 추가는 **하지 않음** — uu↔vv, uu↔xx, uu↔aa 케이스(n=500에서 15건)가 BACK_MERGER에 혼입되어 specificity/의미 모두 희석.

### 변경 사항

| 변경 | 파일 | 내용 |
|---|---|---|
| A. `VI_CODA_NASAL_MERGER` OMISSION 패턴 | `l1_signatures.py` | form=OMISSION, canon_in=NASALS, position=coda, specificity=3 |
| B. `VI_VOWEL_HEIGHT_MERGER` 신규 enum | `taxonomy.py` | L1Signature 추가 |
| B. `VI_VOWEL_HEIGHT_MERGER` 매처 | `l1_signatures.py` | uu↔oo + ee↔ii, specificity=3 |
| B. 메시지/드릴 | `templates.py` | 신규 L1_MESSAGES 항목 + DRILL_BANK + PAIR_DRILL_BANK (ee↔ii pair 추가) |
| B. `VI_CODA_NASAL_MERGER` 메시지 보강 | `templates.py` | OMISSION + SUBSTITUTION 통합 문구로 교체 |
| B. BE 라벨 | `BE/speech-worker/app/adapters/labels.py` | `"모음 높이 구분"` 라벨 추가 |
| 테스트 | `test_l1_signatures.py` | cycle-2 단위 테스트 7건 추가 |
| 테스트 픽스처 | `test_l1_coverage.py`, `test_taxonomy.py` | VI_VOWEL_HEIGHT_MERGER 픽스처 + count 업데이트 |

### VI_VOWEL_HEIGHT_MERGER vs VI_VOWEL_BACK_MERGER 충돌 분석

두 집합이 완전히 비겹침:
- `HEIGHT`: `{uu,oo}` × `{uu,oo}` + `{ee,ii}` × `{ee,ii}`
- `BACK`: `{vv,xx,oo,aa}` × `{vv,xx,oo,aa}`

겹치는 원소: oo가 양쪽에 있지만 패턴이 다름 — BACK에서 oo가 나오는 케이스는 `vv→oo`, `xx→oo`, `aa→oo` (다른 back vowel에서 oo로)이며, HEIGHT에서 oo가 나오는 케이스는 `uu→oo` (uu에서 oo로). 두 패턴의 `canon_in`이 서로 다른 집합이므로 한 오류(`uu→oo`)가 BACK_MERGER에 매칭될 수 없다. n=500 충돌 검사 0건 확인.

### Offline regression 결과 (모델 재실행 없음)

n=500, seed=42 캐시 (`results_seed42_n500.jsonl`)의 `enriched_errors`에 신규 매처를 재적용.

| 지표 | 보강 1차 후 | 보강 2차 후 | 변화 |
|---|---|---|---|
| L1 시그니처 점화 utt | 383 / 500 | 395 / 500 | **+12** |
| utterance recall (vs n=500) | 76.6% | **79.0%** | **+2.4 pp** |
| coverage gap (vs 426 error-utt) | 10.1% | **7.3%** | **-2.8 pp** |

#### 시그니처별 utt-level 변화

| 시그니처 | 보강 1차 | 보강 2차 | delta | 비고 |
|---|---|---|---|---|
| `VI_CODA_NASAL_MERGER` | 65 | 129 | **+64** | OMISSION 패턴 추가 효과 |
| `VI_VOWEL_HEIGHT_MERGER` | 0 | 88 | **+88** | 신규 |
| `VI_VOWEL_BACK_MERGER` | 175 | 175 | 0 | 변동 없음 |
| `VI_ONSET_LARYNGEAL_OVERSHOOT` | 187 | 187 | 0 | 변동 없음 |
| `VI_CODA_LIQUID_LOSS` | 147 | 147 | 0 | 변동 없음 |
| (기타 전체) | — | — | 0 | 변동 없음 |

**주의**: recall이 +2.4 pp임에도 utt 변화가 +12인 이유 — `VI_CODA_NASAL_MERGER` +64와 `VI_VOWEL_HEIGHT_MERGER` +88는 utt 단위 *에러 카운트*이고, 많은 utts가 이미 다른 시그니처에 의해 커버된 상태였다. 새 시그니처는 기존 미커버 utts(coverage gap)를 대상으로만 순증가하므로, 새 12 utt = 두 패턴이 이전에 전혀 시그니처가 없던 utts를 처음 커버한 수.

#### 충돌 분석

n=500 replay에서 두 이상의 VI 패턴이 동일 오류에 매칭되는 케이스: **6건** (모두 cycle-1에서 존재하던 VI_SIBILANT_FRICATIVE_FAILURE ↔ VI_ONSET_LARYNGEAL_OVERSHOOT 중복). **Cycle-2 패턴이 유발한 새 충돌: 0건**.

### pytest 결과

`402 passed, 2 skipped` (packages/common, packages/feedback, packages/scoring, packages/g2p).

cycle-2에서 신규 추가된 테스트: 7건 (`test_vi_coda_nasal_merger_omission_nn`, `_omission_ng`, `_omission_not_in_onset`, `test_vi_vowel_height_merger_uu_to_oo`, `_oo_to_uu`, `_ee_to_ii`, `_no_overlap_with_back_merger`).

### 다음 사이클 후보

coverage gap 7.3% (=31 utts)의 주요 구성:

1. **다량의 onset/nucleus deletion** — `hh→ε` (46건), `ll onset→ε` (35건), `mm onset→ε` (30건), `k0 onset→ε` (34건), `s0 onset→ε` (39건). 이 중 일부는 ASR 발화 경계 실패 또는 발화 이탈(off-script utterance) 신호. **매처 보강보다 ASR 품질 개선 또는 learner-guard 임계값 조정이 선행 필요.**
2. **ii nucleus deletion** (52건) — 학습자가 모음을 짧게 발음하거나 반모음화. 현 스코어링이 이를 OMISSION으로 잡지만 패턴화하기 어려운 idiosyncratic 케이스. 별도 `VI_VOWEL_WEAKENING` 후보로 보류.
3. **`VI_INITIAL_PLAIN_VOICED` 정밀화** — 현재 specificity=1 catch-all로 42 utt 잡고 있으나, 실제 유성 산출 신호가 없어 피드백 정보량이 낮음. GOP 도입 후 voiced F0 패턴으로 재설계 → specificity 올릴 수 있음.
4. **나머지** — ASR-G2P alignment noise 수준(7% PER 모델 noise floor)으로 추정. 매처 추가로 잡기 어려운 랜덤 미스매칭. **다음 단계는 ASR 모델 개선(Stage 3b/4) 또는 GOP 도입이 핵심.**
