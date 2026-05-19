# VI 코호트 분석 — 통합 결정 doc

본 문서는 [vi-matcher-recall-full.md](vi-matcher-recall-full.md) (B-3 full sweep) 와 [vi-threshold-sweep.md](vi-threshold-sweep.md) (B-2 offline 임계값 sweep) 두 분석을 합쳐, **production 임계값 변경 / 매처 보강 / L2 fine-tune** 등 후속 결정의 근거를 정리한다.

분석 코호트: AIHub L2 Korean v2 VI 화자 67,340 utt 중 stratified n=500 (proficiency × topik), duration 3-10s, seed=42.  
체크포인트: `outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075` (Stage 3 balanced).

---

## 1. VI 학습자 코호트의 음향·언어 특성

### 1-1. 데이터 구성

- 전체 67,340 VI utterance, 약 22%(15,403건)가 `prompt`와 `orthographic`이 일치하는 "스크립트 reading" 케이스. 나머지 39.5%는 carrier-phrase 자유 응답 (curriculum doc §2-1). 임의 random sampling 시 39%의 utt가 off-script → 진단 단계의 `high_error_rate` guard에 걸려 스킵.
- 본 분석의 500 utt sample에서도 67건(13.4%)이 같은 이유로 스킵. **이건 매처/임계값 결함이 아니라 데이터 속성**. production에선 정확히 같은 guard가 "다시 읽어주세요" UI 프롬프트를 띄우는 의도된 동작이다.
- Proficiency 분포: Beginner 68.8%, Advance 20.2%, Intermediate 10.2%, Fluent 0.8% (모집단 비례 유지).

### 1-2. 발음 오류 신호 분포

- non-skipped 433 utt에서 raw error 평균 = **9.0 / utt** (성공한 utt 기준; 학습자 발음과 canonical 차이가 큰 utt 위주). L1 시그니처 매칭은 평균 **1.5 / utt**.
- L1 시그니처 점화 utt 비율 (utterance-level recall) = **67.2%** (95% CI: 65–70%). 
- 가장 흔한 L1 패턴 5종 (utt 빈도순):
  1. `VI_CODA_LIQUID_LOSS` — 29.4%
  2. `VI_VOWEL_BACK_MERGER` — 20.6%
  3. `VI_TENSE_CONSONANT_FAILURE` — 18.0%
  4. `VI_DIPHTHONG_SIMPLIFICATION` — 18.0%
  5. `VI_ASPIRATION_DEFICIT` — 14.8%

- 미점화 (n=500에서 0 또는 ≤2건):
  - `VI_NORTHERN_R_FRICATIVE` (2): 실제 드물거나 어두 ㄹ ASR 한계
  - `VI_DIPHTHONG_UI_FAILURE` (0): 자극 부족 — prompt에 ㅢ 음절 거의 없음
  - `VI_VOWEL_QUALITY_LAX` (0): DISTORTION form 미생성 (forced alignment 미통합)
  - `VI_TONAL_INTERFERENCE` (0): 운율 매처 부재 (PROSODIC, design 미스코프)

### 1-3. 발달 단계별 분포

- Beginner의 L1 hit율 70%, Advance가 54%, Fluent가 75%. **Advance가 가장 낮다** — 두 가지 해석:
  - (A) Advance 학습자가 L1 시그니처를 극복하여 매처에 fit 안 되는 idiosyncratic 오류로 이동
  - (B) Advance는 더 어려운 문장 시도 → ASR misalignment 가중 (스킵율 17.8% vs Beginner 13.1%)
- 매처가 등급 무관하게 모든 학습자에 fire하지만, **고급 학습자의 오류 양상이 측정 외 영역에 떨어지는 패턴**이 보인다. 발달 곡선 추적 측면에서 의미 있는 신호.

---

## 2. 우리 매처/임계값이 잘 잡는 / 못 잡는 영역

### 2-1. 잘 잡는 영역

- **종성 ㄹ 처리** (`VI_CODA_LIQUID_LOSS`): 모든 등급에서 TOP 1-2. 자극이 가장 풍부 (라이브러리의 73.8% prompt 포함) + 매처가 OMISSION + SUBSTITUTION 모두 cover. 안정적 fire.
- **모음 백 융합** (`VI_VOWEL_BACK_MERGER`): ㅓ↔ㅡ↔ㅗ 교차. utterance당 평균 1.2 fire — 빈도 가장 높은 패턴 중 하나.
- **경음/격음 산출 실패** (`VI_TENSE_CONSONANT_FAILURE`, `VI_ASPIRATION_DEFICIT`): 자극이 적당히 풍부한 prompt에서 안정적 점화.
- **이중모음 단순화** (`VI_DIPHTHONG_SIMPLIFICATION`): 평이한 일반 케이스 catch.

### 2-2. 못 잡는 영역 (= coverage gap = 21%)

n=500의 non-skipped + raw-error utt 중 21%(90건)에서 매처가 침묵. 그 안에서 가장 많이 등장한 누락 패턴 (B-3 doc TOP 20 uncovered pairs 참조):

1. **`vv → aa` (81회)**: 한국어 ㅓ를 ㅏ로 산출. **`VI_VOWEL_BACK_MERGER`의 `BACK_VOWELS_MERGED` 집합에 ㅏ 부재**. 매처 패턴 1줄 확장으로 즉시 +5% utterance hit 기대. **최우선 보강**.
2. **종성 ㄴ/ㅁ 탈락 (`nn→ε`, `mm→ε`, 합계 100회+)**: `VI_CODA_NASAL_MERGER`는 substitution만 cover하고 OMISSION 미커버. 추가 패턴 도입.
3. **Onset 평음→경음/격음 (`k0→kk`, `c0→ch`, `s0→ss`, 합계 200회+)**: `VI_TENSE_CONSONANT_FAILURE`/`VI_ASPIRATION_DEFICIT`의 *역방향*. 학습자가 평음을 산출하지 못해 강화 카테고리로 vault. **신규 시그니처 (`VI_ONSET_LARYNGEAL_OVERSHOOT`) 후보**.
4. **다수의 발화 시작/중간 deletion (`hh→ε`, `ll→ε`)**: 매처 보강보다는 ASR 끝점 검출 / 발화 모양 분석 영역.

### 2-3. 임계값 sweep 결과 — surface_policy가 유일한 effective 레버

`min_posterior` (0.30–0.55) 및 `max_gop_ratio_suppress` (0.65–0.85)의 60-cell sweep에서, 학습자 노출에 영향을 주는 것은 **`surface_policy` 한 가지뿐**:

| `surface_policy` | avg msgs/utt | 침묵율 (0 msg) | 과잉율 (>2.5 msg) | 적정 zone |
|---|---|---|---|---|
| `l1_only` | 1.51 | 19% | 21% | 47% |
| `l1_plus_process` (prod) | 3.86 | 9% | **54%** | 24% |
| `all` | 7.92 | 1% | 79% | 6% |

`l1_only`는 침묵율 19% (학습자 trust killer), `l1_plus_process`는 과잉율 54%. **단순 threshold 조정으로 sweet spot 도달 불가** — `surface_policy`가 binary on/off design이라는 게 근본 제약.

---

## 3. Production 임계값 변경 권고

### 3-1. 권고 결정 매트릭스

| 결정 항목 | 권고 | 근거 |
|---|---|---|
| `min_posterior` 변경 (0.40) | **No change** | sweep 0.30-0.55 전 구간에서 avg_surfaced 변화 < 0.05. 의미 없음. |
| `max_gop_ratio_suppress` 변경 (0.75) | **No change** | sweep 0.65-0.85 전 구간에서 avg_surfaced 변화 < 0.1. 의미 없음. |
| `max_len_deviation` / `max_error_rate` 변경 | **본 분석 영역 외** | WS6 threshold-sweep-report에서 별도 sweep 완료. 본 task는 영향 측정 안 함. |
| `surface_policy` 변경 (`l1_plus_process` → `l1_only`) | **조건부 Yes** | 매처 coverage 보강 이후. 현재 그대로 변경 시 침묵율 9% → 19% 악화. |
| FE Top-N cap 도입 | **검토 권고** | 백엔드 변경 없이 over-surface 해결 가능. severity DESC + posterior DESC ranking. |

### 3-2. 변경 시 영향 시뮬레이션

#### Scenario A: `surface_policy="l1_only"` 즉시 전환

- avg msgs/utt: 3.86 → **1.51** (-61%)
- 침묵율: 9% → **19%** (+10pp)
- 과잉율: 54% → 21% (-33pp)
- **위험**: 침묵율 +10pp는 trust 손실 risk. 학습자가 "오류는 있는데 피드백이 전혀 없어요" 상태가 되는 비율이 두 배.

#### Scenario B: 매처 보강 + `surface_policy="l1_only"`

매처 보강 가정 (`VI_VOWEL_BACK_MERGER` 확장 + `VI_CODA_NASAL_MERGER` OMISSION 추가):
- L1 hit율: 67% → ~75% (추정)
- avg msgs/utt: 1.51 → ~1.7
- 침묵율: 19% → ~12-14% (추정)
- 적정 zone: 47% → ~55%
- **결정 권장 시점**: 매처 보강 → A/B test 후.

#### Scenario C: Backend 그대로 + FE Top-2 cap

- 백엔드 emit: 변경 없음, 디버깅에 유리.
- FE 노출: utt당 ≤ 2 messages.
- 메시지가 0개 utt 비율: 9% (현행 침묵율).
- 적정 zone (≤2 msg): ~70% (추정 — `l1_plus_process`에서 mid + low + 일부 high의 cumulative).
- **장점**: 백엔드 변경 risk 없음, A/B test 비용 작음.
- **단점**: ranking algorithm 필요. severity + posterior + l1_signature 우선순위 디자인.

### 3-3. 권장 순서

1. **즉시 (이번 사이클)**: 매처 1순위 (`VI_VOWEL_BACK_MERGER` ㅏ 확장) 패치 — 1줄 변경, native 50건 FP 회귀 테스트.
2. **이번 사이클 (병행)**: FE Top-N cap 디자인 검토 — 백엔드 손대지 않고 over-surface 해결.
3. **다음 사이클**: 매처 2-3순위 보강 후 `surface_policy="l1_only"` A/B test.
4. **다다음 사이클**: 신규 시그니처 (`VI_ONSET_LARYNGEAL_OVERSHOOT`) 디자인 + DISTORTION form 활성화 (WS3 이후).

---

## 4. 다음 사이클 후보 작업

### 4-1. 매처 보강 (우선순위순)

| 순위 | 변경 | 예상 hit gain | risk |
|---|---|---|---|
| 1 | `VI_VOWEL_BACK_MERGER`: `BACK_VOWELS_MERGED`에 `aa` 추가 | +50~80 errors, +5% utt hit | native FP 검증 필요 |
| 2 | `VI_CODA_NASAL_MERGER`: OMISSION 패턴 추가 (canon_in=NASALS, position=coda) | +60~80 errors | 다른 시그니처 충돌 없음 |
| 3 | `VI_ONSET_LARYNGEAL_OVERSHOOT` 신규 시그니처 | +150~200 errors | 충돌 가능성. specificity 디자인 필요. |
| 4 | `VI_DIPHTHONG_UI_FAILURE` 매처는 그대로 — 라이브러리 prompt에 ㅢ 음절 보강 (큐레이션) | +5~10 errors | 데이터 작업 |

매처 패치 검증은 `AI/outputs/vi-matcher-recall-full/cache/` 의 cached logits을 재사용하면 모델 재실행 없이 12초 / 60-cell 가능 (B-2 sweep와 동일 패턴). offline regression cycle을 통해 한 PR 안에서 hit% 변화와 native FP를 동시에 측정 가능.

### 4-2. 새 L1 시그니처 후보

- **`VI_ONSET_LARYNGEAL_OVERSHOOT`**: onset 평음을 경음/격음으로 산출 (`k0→kk/kh`, `c0→ch`, `s0→ss`, `t0→tt/th`, etc.). n=500에서 약 200건 자극. 학습자가 한국어 평음(spread glottis)을 산출하지 못해 강화 series로 vault — 베트남어 모국어 화자에 잘 관찰되는 패턴 (특히 어두 strong-onset).
- **`VI_ONSET_NASAL_LOSS`** (잠정): 어두 비음 ㄴ/ㅁ 탈락 (n=500에서 80여 건). 다른 시그니처와 겹치지 않는다면 분리 도입.

### 4-3. L2 fine-tune 필요성

매처가 못 잡는 21% utt의 raw error pair 분석에서, 일부는 **ASR 자체의 한계**를 보인다:
- 발화 시작 음소(특히 `hh`, `ll`, `ng`) deletion 빈도가 매우 높음 (utt당 평균 1.5건). 이는 학습자 오류라기보단 짧은 음성 끝점 검출의 ASR 약점일 수 있음.
- `vv→aa` 같은 모음 substitution은 명백히 학습자 오류 측이지만, 모음 일반 deletion이 매우 흔함 — 학습자 발음이 약해 ASR이 segment를 잡지 못한 가능성.

이는 **L2 fine-tune (B-1) 의 후보 근거가 될 수 있다**:
- 현 모델은 native-only 학습 (seoul + zeroth_korean 분리, AIHub L2는 학습 데이터에 미포함).
- 학습자 분포에서 음성 특성 (모음 약화, onset 누락) 이 native와 크게 다르면, 모델이 학습자 발음 자체를 인식하지 못해 측정 영역이 작아짐.
- **결정 기준**: 매처 보강 시리즈 (위 4-1)를 시도한 뒤에도 utterance-level recall이 80% 미만에 머무른다면 L2 fine-tune 가치 — 현재 (matcher 보강 없이) 67%, 보강 후 추정 75% → 약 5pp 더 끌어올려야 80% 도달.

**B-1 (L2 fine-tune) 결정의 quantitative gate**: 매처 보강 후 utterance recall ≥ 80% 도달 못 하면 L2 fine-tune 의 ROI 명확.

### 4-4. 데이터 큐레이션 후보

- **ㅢ 포함 prompt 부족** → `VI_DIPHTHONG_UI_FAILURE` 평가 불가. AIHub manifest의 unique prompt set에 ㅢ를 가진 문장을 raw에서 발굴하여 라이브러리 보강.
- **북부 베트남 화자 식별** → `VI_NORTHERN_R_FRICATIVE`이 실제 드문지 vs 매처 한계인지 가르기 위해, 어두 ㄹ을 가진 prompt에서 점화 비율을 별도 측정.
- **자유 응답(off-script) 활용**: 39%의 자유 응답 데이터는 매처 평가에 못 쓰이지만, **대화 모드** (conversation feature) 에 적합 — `BE/core-service/conversation` 도메인의 input source로 분리 활용.

---

## 5. 결정 요약 (Action items)

| ID | 작업 | 결정 | 영향 |
|---|---|---|---|
| A1 | `VI_VOWEL_BACK_MERGER`에 ㅏ 추가 (1줄 패치) | **GO** (이번 사이클) | utterance hit +5% 예상, FP risk 낮음 |
| A2 | FE Top-N (N=2) cap 디자인 | **검토** (이번 사이클) | over-surface 즉시 해결, 백엔드 무관 |
| A3 | `VI_CODA_NASAL_MERGER` OMISSION 패턴 | **GO with regression** (다음 사이클) | utterance hit +3-5%, native FP 측정 필요 |
| A4 | `surface_policy="l1_only"` 전환 | **HOLD** | A1-A3 완료 후 A/B test |
| A5 | `VI_ONSET_LARYNGEAL_OVERSHOOT` 신규 시그니처 | **DESIGN** (다음 사이클) | n=500에서 자극 200건+, 시그니처 specificity 디자인 필요 |
| A6 | `min_posterior` / GOP 임계값 변경 | **NO ACTION** | sweep에서 effective lever 아님 |
| A7 | L2 fine-tune (B-1) | **GATE on recall ≥ 80% post-매처-보강** | A1-A3, A5 후 측정 |
| A8 | ㅢ 포함 prompt 큐레이션 | **DATA WORK** (장기) | `VI_DIPHTHONG_UI_FAILURE` 평가 가능화 |

본 분석의 캐시된 ASR 출력(`AI/outputs/vi-matcher-recall-full/cache/`)은 매처 변경 검증의 offline regression bed로 그대로 재사용 가능 — 매처 패치마다 30초 안에 hit% / message count 변화를 측정할 수 있는 인프라가 준비되어 있다.
