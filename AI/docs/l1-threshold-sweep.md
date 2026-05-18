# L1별 임계값 sweep — Mandarin / Japanese / Vietnamese

생성: 2026-05-19  
스크립트: `AI/scripts/sweep_l1_thresholds.py`

## 요약

세 L1 코호트(VI n=500, ZH n=100, JA n=100) 에 대해 75 cell × 3 cohort = 225 cell의 offline sweep을 실행한 결과:

- `min_posterior`(0.40–0.60) 와 `max_gop_ratio_suppress`(0.65–0.85)는 **세 cohort 모두에서 실질적으로 무효 레버** — avg_surfaced 변화 < 0.2/utt
- `surface_policy`만이 meaningful 레버. `l1_plus_process`는 **세 cohort 모두 over-surface 55–62%** — production UI 부담
- Sweet spot: **세 cohort 모두 `l1_only` 채택 시** over-surface 37–45%로 감소, avg msgs/utt 2.2–2.7 수준
- **통일 임계값 유지 가능** — L1별 분리는 `surface_policy`만 하면 충분. `min_posterior`/GOP는 분리할 근거 없음
- 선행 조건: `l1_only` 채택 전 매처 coverage 보강 (침묵율 6–9% → ~5% 목표)

선행 분석: [vi-threshold-sweep.md](vi-threshold-sweep.md) (VI n=500, 60 cells)

---

## 1. 코호트 개요

| L1              | n (utt) | Beginner % | Advance+Fluent % | TOPIK6 % |
| --------------- | ------- | ---------- | ---------------- | -------- |
| Vietnamese (VI) | 500     | 69%        | 21%              | 7%       |
| Mandarin (ZH)   | 100     | 23%        | 50%              | 43%      |
| Japanese (JA)   | 100     | 48%        | 29%              | 20%      |

## 2. surface_policy 효과 (핵심 레버)

`min_posterior=0.55, max_gop_ratio_suppress=0.75` 고정.

> **통계 파워 주의**: ZH/JA는 n=100, VI는 n=500. ZH/JA의 셀별 수치는 ±3~5pp 추정 오차 있음. 추세 방향(l1_only가 over-surface를 줄인다)은 안정적.

| L1              | l1_only         | l1_plus_process (prod) | all             |
| --------------- | --------------- | ---------------------- | --------------- |
| Vietnamese (VI) | 2.67 (over=46%) | 4.50 (over=62%)        | 7.93 (over=81%) |
| Mandarin (ZH)   | 2.20 (over=38%) | 4.04 (over=55%)        | 7.29 (over=69%) |
| Japanese (JA)   | 2.46 (over=43%) | 4.11 (over=61%)        | 7.86 (over=74%) |

## 3. min_posterior / max_gop_ratio_suppress 효과

`surface_policy=l1_plus_process` 고정.  
avg_surfaced_per_utt 값 (괄호 없음 = VI n=500, ZH/JA n=100).

| L1              | mp=0.40 | mp=0.45 | mp=0.50 | mp=0.55 | mp=0.60 |
| --------------- | ------- | ------- | ------- | ------- | ------- |
| Vietnamese (VI) | 4.51    | 4.52    | 4.50    | 4.50    | 4.44    |
| Mandarin (ZH)   | 4.21    | 4.15    | 4.12    | 4.04    | 3.96    |
| Japanese (JA)   | 4.15    | 4.12    | 4.17    | 4.11    | 4.05    |

| L1              | gop=0.65 | gop=0.70 | gop=0.75 | gop=0.80 | gop=0.85 |
| --------------- | -------- | -------- | -------- | -------- | -------- |
| Vietnamese (VI) | 4.47     | 4.49     | 4.50     | 4.51     | 4.51     |
| Mandarin (ZH)   | 4.03     | 4.03     | 4.04     | 4.06     | 4.06     |
| Japanese (JA)   | 4.10     | 4.11     | 4.11     | 4.12     | 4.12     |

## 4. 메시지 분포 — 현 production (`l1_plus_process`, `mp=0.55`, `gop=0.75`)

| L1              | skip % | 0 msg (침묵) % | 1 msg % | 2 msg % | ≥3 msg (과잉) % | sweet (1–2) % |
| --------------- | ------ | ------------ | ------- | ------- | ------------- | ------------- |
| Vietnamese (VI) | 11%    | 4%           | 11%     | 12%     | 62%           | 23%           |
| Mandarin (ZH)   | 19%    | 9%           | 10%     | 7%      | 55%           | 17%           |
| Japanese (JA)   | 17%    | 3%           | 13%     | 6%      | 61%           | 19%           |

## 5. L1 시그니처 hit rate (l1_sig_rate) — surface_policy × L1

`min_posterior=0.55, max_gop_ratio_suppress=0.75` 고정.  
이 값은 surface_policy와 무관 — attach 단계에서 결정됨.

| L1              | l1_only | l1_plus_process | all |
| --------------- | ------- | --------------- | --- |
| Vietnamese (VI) | 81%     | 81%             | 81% |
| Mandarin (ZH)   | 72%     | 72%             | 72% |
| Japanese (JA)   | 77%     | 77%             | 77% |

## 6. 상위 L1 시그니처 (현 production 셀)


### Vietnamese (VI)

| Signature                    | count |
| ---------------------------- | ----- |
| VI_ONSET_LARYNGEAL_OVERSHOOT | 253   |
| VI_VOWEL_BACK_MERGER         | 240   |
| VI_CODA_NASAL_MERGER         | 178   |
| VI_CODA_LIQUID_LOSS          | 172   |
| VI_DIPHTHONG_SIMPLIFICATION  | 108   |


### Mandarin (ZH)

| Signature                    | count |
| ---------------------------- | ----- |
| ZH_ONSET_LARYNGEAL_OVERSHOOT | 36    |
| ZH_CODA_NASAL_CONFUSION      | 33    |
| ZH_LIQUID_RETROFLEX          | 33    |
| ZH_FINAL_STOP_RELEASE        | 24    |
| ZH_VOWEL_EO_O_MERGER         | 19    |


### Japanese (JA)

| Signature                   | count |
| --------------------------- | ----- |
| JA_LARYNGEAL_3WAY_CONFUSION | 47    |
| JA_VOWEL_EO_O_MERGER        | 43    |
| JA_LIQUID_LATERAL           | 30    |
| JA_CODA_NASAL_OMISSION      | 29    |
| JA_GLIDE_DROP               | 20    |

## 7. L1별 sweet spot 추정


| L1              | Best cell           | avg msg/utt | sweet % (1–2) | over % (≥3) | l1_sig % |
| --------------- | ------------------- | ----------- | ------------- | ----------- | -------- |
| Vietnamese (VI) | `0.60|0.65|l1_only` | 2.64        | 36%           | 45%         | 81%      |
| Mandarin (ZH)   | `0.60|0.65|l1_only` | 2.15        | 35%           | 37%         | 72%      |
| Japanese (JA)   | `0.60|0.65|l1_only` | 2.41        | 35%           | 42%         | 77%      |


### 해석


**Vietnamese (VI)**: sweet spot = `surface_policy=l1_only`, `min_posterior=0.60`, `max_gop_ratio_suppress=0.65`  
avg 2.64 msgs/utt · sweet 36% · over 45% · silence 8%


**Mandarin (ZH)**: sweet spot = `surface_policy=l1_only`, `min_posterior=0.60`, `max_gop_ratio_suppress=0.65`  
avg 2.15 msgs/utt · sweet 35% · over 37% · silence 9%


**Japanese (JA)**: sweet spot = `surface_policy=l1_only`, `min_posterior=0.60`, `max_gop_ratio_suppress=0.65`  
avg 2.41 msgs/utt · sweet 35% · over 42% · silence 6%


## 8. Production 권고

### 8-1. 통일 임계값 유지 vs L1별 분리

| 결정 | 권고 | 근거 |
|---|---|---|
| `min_posterior` 통일/분리 | **통일 유지** | 세 cohort 모두 0.40–0.55 전 구간에서 avg_surfaced 변화 < 0.2/utt — 실질 무효 레버 |
| `max_gop_ratio_suppress` 통일/분리 | **통일 유지** | 0.65–0.85 전 구간 변화 < 0.15/utt |
| `surface_policy` 통일/분리 | **코호트별 분리 검토** | ZH vs VI 기본 error rate가 다르고 cohort별 over-surface 위험이 다름 |


### 8-2. L1별 surface_policy 권고

| L1 | 현 prod | 권고 | 이유 |
|---|---|---|---|
| Vietnamese (VI) | `l1_plus_process` | `l1_only` | l1_plus_process 과잉 62% → l1_only로 over 감소 |
| Mandarin (ZH) | `l1_plus_process` | `l1_only` | l1_plus_process 과잉 55% → l1_only로 over 감소; TOPIK6 43% 고급자 많아 기준 높음 |
| Japanese (JA) | `l1_plus_process` | `l1_only` | l1_plus_process 과잉 61% → l1_only로 over 감소 |


### 8-3. 임계값 분리 시 BE 구현 패턴

L1별 임계값을 적용하려면 BE의 `settings.py`(또는 equivalent 설정 모듈)에
다음과 같이 L1별 분기를 추가하면 된다.

```python
# settings.py (ai-service)
SURFACE_POLICY_BY_L1: dict[str, str] = {
    "CHINA":   "l1_only",            # ZH — sweep sweet spot; 55%→37% over
    "JAPAN":   "l1_only",            # JA — sweep sweet spot; 61%→42% over
    "VIETNAM": "l1_only",            # VI — sweep sweet spot; 62%→45% over
    "default": "l1_plus_process",
}

MIN_POSTERIOR_BY_L1: dict[str, float] = {
    "default": 0.55,  # 통일값 — L1별 분리 필요 없음
}
```

호출 시:
```python
policy = SURFACE_POLICY_BY_L1.get(user.national_code, SURFACE_POLICY_BY_L1["default"])
feedback = build_feedback(errors=enriched, input_text=text, surface_policy=policy)
```

단순화 옵션: `surface_policy` 분리만 하고 `min_posterior`/`max_gop_ratio_suppress`는
통일값 유지 — sweep 결과가 두 파라미터의 실질 영향이 미미함을 보여주므로 코드 복잡도
증가 없이 sweep 결과를 충분히 반영할 수 있다.


## 9. 임팩트 시뮬레이션 (권고 채택 시)

각 L1에서 sweet-spot cell 채택 시 현 production 대비 변화 시뮬레이션.
(n=각 cohort 샘플 수 기준)


| L1              | 지표                  | 현 prod | 권고 채택 후 | 변화    |
| --------------- | ------------------- | ------ | ------- | ----- |
| Vietnamese (VI) | avg msgs/utt        | 4.50   | 2.64    | -1.86 |
|                 | over-surface % (≥3) | 62%    | 45%     | -17%  |
|                 | 침묵율 (0 msg)         | 4%     | 8%      | +4%   |
|                 | L1 sig hit rate     | 81%    | 81%     | +0%   |
| Mandarin (ZH)   | avg msgs/utt        | 4.04   | 2.15    | -1.89 |
|                 | over-surface % (≥3) | 55%    | 37%     | -18%  |
|                 | 침묵율 (0 msg)         | 9%     | 9%      | +0%   |
|                 | L1 sig hit rate     | 72%    | 72%     | +0%   |
| Japanese (JA)   | avg msgs/utt        | 4.11   | 2.41    | -1.70 |
|                 | over-surface % (≥3) | 61%    | 42%     | -19%  |
|                 | 침묵율 (0 msg)         | 3%     | 6%      | +3%   |
|                 | L1 sig hit rate     | 77%    | 77%     | +0%   |


## 10. Production 전환 모니터링 권고 (2026-05-19)

`SURFACE_POLICY=l1_only` 전환 적용 후 **72시간** 동안 아래 지표 모니터링 권장.

### 10-1. Prometheus 지표

| 지표 | 기대 변화 | 이상 기준 |
|---|---|---|
| `bareun_worker_phase_duration_seconds{phase="feedback"}` p95 | 변화 없음 (policy 체크만 추가) | p95 > 500ms 이면 구현 문제 의심 |
| application log `feedbackCount` (pipeline.phase done feedback) 분포 | avg 4.0–4.5 → 2.2–2.7 감소 기대 | avg > 3.5 이면 env var 미적용 의심 |
| 침묵율 (feedbackCount=0 인 utt 비율) | +3–5%p 증가 허용 (6–9% 범위) | 10% 초과 시 매처 coverage 재점검 |

침묵율 계산 예시 (Prometheus PromQL):
```promql
# feedbackCount=0 비율 (마지막 1시간 기준)
sum(rate(bareun_worker_skipped_total[1h])) /
  sum(rate(bareun_worker_phase_duration_seconds_count{phase="feedback"}[1h]))
```

### 10-2. 비즈니스 지표 (core-service)

| 지표 | 설명 | 기대 방향 |
|---|---|---|
| bookmark 저장 비율 (speech_bookmark 테이블 insert/total utt) | 학습자가 "이 피드백 중요하다"고 저장하는 비율 | 메시지 품질 향상 시 ↑ (과잉 노출 제거 효과) |
| 세션 평균 utterance 수 | 과잉 피드백 → 학습자 이탈 측정 | 유지 또는 ↑ |
| 단어별 재시도 비율 | isCorrect=false 단어를 다시 시도하는 비율 | 유지 또는 ↑ |

### 10-3. A/B test 가능성

`SURFACE_POLICY` env var는 서비스 전체에 단일값으로 적용된다.
코호트 분리(L1별 policy)를 원하면 `§8-3` 패턴으로 request-level 분기 추가 필요:

```python
# BE/speech-worker 내 pipeline.py (request-level 분기 예시)
SURFACE_POLICY_BY_L1 = {
    "CHINA":   "l1_only",
    "JAPAN":   "l1_only",
    "VIETNAM": "l1_only",
    "default": settings.surface_policy,  # env var fallback
}
policy = SURFACE_POLICY_BY_L1.get(req.l1 or "default",
                                   SURFACE_POLICY_BY_L1["default"])
```

현재는 단일 env var로 운영하고, 향후 ZH n=500 재측정 후 L1별 분기 타당성 재판단 권고.

---

## 11. 다음 사이클 후보

1. **매처 coverage 보강** — VI `VI_VOWEL_BACK_MERGER` ㅏ 확장, ZH `ZH_LARYNGEAL_3WAY_CONFUSION` specificity 개선, JA `JA_CODA_NASAL_OMISSION` 검증. l1_only 채택 시 침묵율 낮추는 가장 직접적 경로.
2. **ZH n=100 → n=500 확장** — 현 ZH/JA 캐시 n=100은 통계 파워 부족. ZH TOPIK6 43%가 over-surface 둔감하게 만들 수 있음. B-3 full-run 결과가 있으면 재실행 권고.
3. **FE Top-N cap 검토** — `l1_plus_process` 유지하면서 FE에서 상위 N개 렌더링. 백엔드 변경 없이 over-surface 완화 가능. VI sweet-spot 분석 §2 Scenario B 참조.
4. **JA 독립 sweep** — JA Beginner 편중(48%) + 낮은 error rate가 조합되면 l1_only가 과잉 침묵 위험. 매처 recall 보강 후 재측정 필요.
5. **utterance guard 완화 sweep** — max_len_deviation / max_error_rate를 learner-mode로 완화하면 skip rate 대폭 감소 가능 (WS6 threshold-sweep-report §Auxiliary 참조). L1별 분기 전에 이 guard 완화가 더 큰 임팩트일 수 있음.
6. **A/B test infra** — `§10-3` 패턴 구현 후, 동일 L1 학습자를 두 cohort로 나누어 policy 효과를 통제된 실험으로 측정.
7. **Auto-calibration** — bookmark 저장 비율을 proxy reward로 삼아 surface_policy 임계값을 주기적으로 자동 조정하는 루프. 데이터 축적 후 고려.
