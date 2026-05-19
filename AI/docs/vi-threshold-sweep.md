# VI 임계값 sweep — Precision/Recall 트레이드오프

[vi-matcher-recall-full.md](vi-matcher-recall-full.md)의 n=500 VI 코호트 결과를 입력으로, scoring 임계값과 surface_policy 변화가 학습자가 보는 feedback 메시지 분포에 미치는 효과를 측정한다. **모델 재실행 없는 offline sweep** — 캐시된 logits/posteriors에 대해 `diagnose_utterance`만 재실행.

## 설정

| 항목 | 값 |
|---|---|
| 입력 | `AI/outputs/vi-matcher-recall-full/results_seed42_n500.jsonl` + cached ASR npz |
| 스크립트 | `AI/scripts/sweep_vi_thresholds.py` |
| 임계값 grid | 4 × 5 × 3 = **60 cells**, 각각 500 utt = 30,000 diagnose calls |
| 측정 시간 | 12.3 s (no GPU, no model forward) |

### 임계값 격자

| Parameter | 후보 값 | 현 production default |
|---|---|---|
| `min_posterior` | 0.30, 0.40, 0.45, 0.55 | **0.40** |
| `max_gop_ratio_suppress` | 0.65, 0.70, 0.75, 0.80, 0.85 | **0.75** |
| `surface_policy` | `l1_only`, `l1_plus_process`, `all` | **`l1_plus_process`** |

고정값 (이 sweep에서는 변경하지 않음): `max_len_deviation=1.0`, `max_error_rate=0.70`. 이 utterance-level guard는 별도 sweep 영역 (WS6 threshold-sweep-report 참조).

---

## 1. 핵심 관찰: surface_policy가 유일한 effective 레버

세 파라미터 중 학습자 노출에 의미 있는 변화를 주는 것은 `surface_policy`뿐이다.

### 1-1. `avg_surfaced_per_utt` (gop=0.75 fixed)

| `min_posterior` \ `surface_policy` | `l1_only` | `l1_plus_process` | `all` |
|---|---|---|---|
| 0.30 | 1.50 | 3.82 | 7.88 |
| 0.40 (prod) | **1.51** | **3.86** | **7.92** |
| 0.45 | 1.53 | 3.87 | 7.96 |
| 0.55 | 1.50 | 3.85 | 7.93 |

`min_posterior`이 0.30 → 0.55로 변해도 avg_surfaced의 변화는 **< 0.04 msgs/utt** — 의미 없는 수준. `surface_policy`만 보면 **1.5 → 3.9 → 7.9** 로 단조 증가, 거의 5배 차이.

### 1-2. `avg_surfaced_per_utt` (min_posterior=0.40 fixed)

| `max_gop_ratio_suppress` \ `surface_policy` | `l1_only` | `l1_plus_process` | `all` |
|---|---|---|---|
| 0.65 | 1.50 | 3.83 | 7.88 |
| 0.70 | 1.51 | 3.86 | 7.91 |
| 0.75 (prod) | 1.51 | 3.86 | 7.92 |
| 0.80 | 1.52 | 3.87 | 7.93 |
| 0.85 | 1.52 | 3.88 | 7.96 |

GOP gate도 0.65 → 0.85 전 범위에서 **< 0.1 msgs/utt** 변화. 사실상 무효 레버.

### 1-3. L1 시그니처 점화율은 surface_policy와 무관

| `min_posterior` | L1 sig hit rate (utt %) |
|---|---|
| 0.30 | 67.0% |
| 0.40 | 67.2% |
| 0.45 | 67.8% |
| 0.55 | 69.0% |

`surface_policy`는 message rendering 단계의 필터이므로 attach 단계의 L1 hit rate를 변화시키지 않는다 — `min_posterior`만 영향을 줌. 0.30 → 0.55로 stricter 할수록 미세하게 hit rate가 올라가는 이유는 low-posterior insertion (= noise일 가능성 큰 오류) 가 줄면서 noise-driven 매처 거짓 hit가 줄어들기 때문 (L1 시그니처는 form/canon/realized에만 매칭하므로 posterior gate 통과 후에 부여됨).

**시사**: 모델 정밀도가 충분히 높아 (Stage 3 test PER 7.07%) 0.30 ~ 0.55 모든 posterior 구간에서 ASR 출력이 매처 매칭에 안정적이다. **min_posterior/GOP는 메시지 양에 영향을 거의 주지 못함.**

---

## 2. 메시지 양 분포: 적정 vs 과잉 vs 적음

학습자 경험을 직접 보여주는 단일 지표는 utterance당 메시지 개수의 분포다.

`mp=0.40, gop=0.75` 고정, surface_policy만 변화:

| Bucket | `l1_only` | `l1_plus_process` (prod) | `all` |
|---|---|---|---|
| 스킵 (high error rate) | 13% | 13% | 13% |
| 적음 (`≤0.3` msg/utt 사실상 침묵) | **19%** | 9% | 1% |
| 적정 (0.3 < msg/utt ≤ 2.5) | 47% | 24% | 6% |
| 과잉 (> 2.5 msg/utt) | 21% | **54%** | **79%** |
| **L1 sig fire 비율** | 67% | 67% | 67% |
| **avg msg/utt** | 1.51 | 3.86 | 7.92 |

**관찰**:
- **`l1_only`**: 19% utterance가 침묵, 21%만 wall-of-red — bimodal하게 갈림. **19% 침묵이 문제**: 매처가 fire한 패턴이 0개면 그 학습자는 즉시 "발음 좋아요" 류로 떨어진다. 실제 21%의 utt이 coverage gap (오류는 있는데 매처 fire 안 됨)인 점을 감안하면 거의 정확히 들어맞는 숫자다.
- **`l1_plus_process` (prod)**: 침묵 9%, 과잉 **54%**. L1 시그니처에 잡히지 않은 오류라도 phonological_process 태그가 있으면 surface 되기 때문에 메시지가 급증. utterance당 평균 3.86 메시지인데, **54%의 utt가 2.5개 초과** — 학습자 UI 디자인에 따라 wall-of-red 위험.
- **`all`**: 침묵 1%, **79%가 과잉**. 디버깅용 외에는 부적합.

**결론**: production VI 사용자에게는 `l1_only`가 정보가 너무 적고, `l1_plus_process`가 정보 과잉이다. 둘 다 sweet spot에 안 들어간다.

---

## 3. Sweet spot 후보 — 단순 임계값 조정으로 도달 불가

위 표가 보여주는 핵심 통찰: **현재 사용 가능한 임계값/policy 조합 안에서는 "적정" (mid bucket: 0.3 < msg/utt ≤ 2.5)에 들어가는 utterance 비율을 50% 이상으로 끌어올릴 수 있는 cell이 없다.** 가장 가까운 것이 `l1_only` 의 47%인데, 그 비용으로 19%의 침묵이 발생한다.

### 산술적 sweet spot

학습자에게 1~2개 메시지를 surface하고 싶다면:
- `l1_only`로는 67%의 utt이 L1 sig를 fire하지만 평균 1.51개 메시지 → 한 utt에 2개 이상의 sig가 동시 fire하는 경우(33% utt)는 적정 범위 안.
- `l1_plus_process`는 phonological_process 오류가 utterance당 평균 2.3개 추가되어 즉시 과잉.
- **단순 threshold 조정만으로 "적정" zone을 넓힐 수 없다** — `surface_policy` 자체의 디자인이 binary on/off라는 게 근본 제약.

### 권고 1: `l1_only`를 새 default로 채택 (조건부)

- **장점**: 평균 1.51 msgs/utt, 67% utterance에서 최소 1개 L1-tagged 메시지 surface. wall-of-red 위험이 prod 대비 1/2.5배.
- **단점**: 19% 침묵율. **이게 가장 큰 risk**: 학습자가 "오류가 있는데 피드백이 전혀 없어요" 상태가 됨. WS1 베이스라인의 unclear_rate와 같은 트러스트 킬러.
- **조건**: 침묵 19%를 보완하려면 매처 coverage 보강이 선행되어야 함. recall-full doc의 "후속 매처 작업" 1순위 (`VI_VOWEL_BACK_MERGER` ㅏ 확장)로 +5% 정도 coverage 추가 가능, 2~3순위까지 적용하면 침묵율을 12% 수준으로 낮출 수 있을 것으로 추정.

### 권고 2: production 임계값은 그대로, `surface_policy` 결정만 명시화

- 현 `l1_plus_process` 유지 시: 평균 3.86 msgs/utt + 54% over-surface 위험을 **UI layer cap (top-N rendering)** 으로 해결.
- 백엔드는 모든 진단을 emit, 프런트가 상위 N개만 노출. 메시지 ranking은 `severity`(warn > info) → `posterior` 순. 이렇게 하면 백엔드 변경 없이 "학습자에게 보여줄 메시지 수" 단일 hyperparameter로 통제 가능.

### 권고 3: `min_posterior`와 GOP는 그대로 두기

이 sweep이 명확히 보여준 것: **이 두 파라미터는 학습자 UX에 영향을 주지 못함**. 변경 가치 거의 없음. (단, native FP 측면에선 WS6 sweep이 이미 다룸 — 그쪽 결론 유지.)

---

## 4. 시뮬레이션: 권고 채택 시 production 메시지 분포

### Scenario A: `surface_policy="l1_only"` 채택 (매처 보강 후)

500 utt 기준 시뮬레이션 (현 매처):

| 지표 | 현 prod (`l1_plus_process`) | 변경 (`l1_only`) | 변화 |
|---|---|---|---|
| avg msgs/utt | 3.86 | **1.51** | -2.35 (-61%) |
| utt 침묵율 (0 msg) | 9% | **19%** | +10pp |
| over-surface 비율 (>2.5 msg) | 54% | **21%** | -33pp |
| L1 sig fire 비율 | 67% | 67% | 0 |
| 적정 zone (0.3-2.5 msg) | 24% | **47%** | +23pp |

매처 보강 후 (가정: +5% coverage):

| 지표 | 매처 보강 + `l1_only` |
|---|---|
| avg msgs/utt | ~1.7 (추정) |
| 침묵율 | ~14% |
| 적정 zone | ~52% |

### Scenario B: 백엔드 그대로 + FE에서 Top-N cap (N=2)

- 백엔드 emit는 변경 없음. FE가 utt당 최대 2개 메시지만 렌더.
- 적정 zone (msg ≤ 2) 비율: ~70% (l1_plus_process의 mid+low+high≤2 합계 추정).
- 침묵율: 9% (백엔드 emit 0건 케이스만).
- 시그니처 우선순위 (severity DESC, posterior DESC)로 ranking 필요.

**시뮬레이션은 정확한 emit 데이터의 사후 분석으로 가능** — `vi_sweep_n500.json`의 cell별 `surfaced_dist`를 적용한 cumulative 카운트로 구할 수 있다. 본 분석은 이를 위한 input data를 남겨둔다.

---

## 5. 결정 권고 요약

| 결정 항목 | 권고 | 이유 |
|---|---|---|
| `min_posterior` 변경 | **No** | sweep에서 0.30-0.55 전 구간 무효 |
| `max_gop_ratio_suppress` 변경 | **No** | sweep에서 0.65-0.85 전 구간 무효 |
| `surface_policy` 변경 (l1_plus_process → l1_only) | **조건부 Yes** | 매처 coverage 보강 (VI_VOWEL_BACK_MERGER 확장 등) **이후** |
| Top-N FE cap 도입 | **검토 권고** | 백엔드 변경 없이 over-surface 해결, 매처 보강과 직교 |

**Production scoring 코드 변경은 본 task에서 수행하지 않음**. 위 권고는 후속 WS / 별도 결정 doc(`vi-cohort-analysis.md`)에서 commit 결정을 받아야 한다.

---

## 부록: 60 cells 전체 결과 (간이)

`mp \\ gop` 표는 `surface_policy=l1_plus_process` (prod default) 기준 `avg_surfaced_per_utt`. 무효 레버 시각 증명용.

| `mp` \ `gop` | 0.65 | 0.70 | 0.75 | 0.80 | 0.85 |
|---|---|---|---|---|---|
| 0.30 | 3.83 | 3.86 | 3.82 | 3.83 | 3.84 |
| 0.40 | 3.83 | 3.86 | 3.86 | 3.87 | 3.88 |
| 0.45 | 3.85 | 3.87 | 3.87 | 3.88 | 3.89 |
| 0.55 | 3.82 | 3.84 | 3.85 | 3.85 | 3.85 |

20 cells × variance < 0.12 → flat. `surface_policy`만이 의미 있는 control.

전체 60 cell raw 결과: `AI/outputs/vi-matcher-recall-full/vi_sweep_n500.json`.
