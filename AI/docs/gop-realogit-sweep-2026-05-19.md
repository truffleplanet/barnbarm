# GOP real-logit sweep + native-FP frame audit (2026-05-19)

**Branch**: `AI/Feat/gop-realogit-sweep`  
**Checkpoint**: `/home/j-k14a302/S14P31A302/AI/outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075`  
**Sample**: L2 = 3 cohorts x 500 = 1500, native = 2 sources x 750 = 1500  
**Seed**: 20260519  

Raw artefacts in `outputs/gop-realogit-sweep-2026-05-19/`:
`per_utt.jsonl`, `gop_distribution.jsonl`, `summary.json`, `native_surfaced_sample100.jsonl`, `sample_meta.json`, `cache/`.

## TL;DR

Three-metric reframing (avg messages per utt, L2 any-msg recall, L2 silence rate):

| | surface_policy=l1_only (soft GOP) | surface_policy=all (soft GOP) |
| --- | ---: | ---: |
| native `mean_messages` | 0.0000 | 1.7026 |
| L2 `any_msg_rate` (≡ L2 recall) | 0.0% | 69.4% |
| L2 `silence_rate` | 100.0% | 30.6% |

**Reading**: `l1_only` makes both native messages and L2 recall collapse — i.e. the gate is not separating learner-from-native errors, it's suppressing everything.  The pre-pivot `native_FP_rate` number was load-bearing on this single dimension and missed that the cure was worse than the disease.

## 2. GOP-ratio distribution (real logits, per substitution op)

| stratum | n | median | p75 | p90 | p95 | mean | frac > 0.75 | frac > 1.0 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| L2 / soft | 3465 | 0.0019 | 0.0429 | 0.3164 | 0.5462 | 0.0820 | 2.0% | 0.0% |
| L2 / forced | 3427 | 0.0648 | 0.7217 | 19.8642 | 277.1937 | 3181.5823 | 24.5% | 21.3% |
| native / soft | 1564 | 0.1118 | 0.3744 | 0.6751 | 0.8364 | 0.2279 | 7.6% | 0.0% |

**`max_gop_ratio_suppress=0.75` reads off the L2-soft distribution above:** 2.0% of L2 substitution ops are currently suppressed at the default cutoff.  Whether 0.75 is the right knob depends on which class the system *should* be suppressing — see §5 qualitative classification.

Top 10 L2 substitution canonical phonemes (soft GOP):

| canonical | n | median | p75 | p90 | p95 | frac > 0.75 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `uu` | 276 | 0.0028 | 0.0500 | 0.3519 | 0.5160 | 1.1% |
| `oo` | 267 | 0.0023 | 0.0382 | 0.3300 | 0.5215 | 1.9% |
| `k0` | 244 | 0.0036 | 0.0475 | 0.3478 | 0.5538 | 1.6% |
| `ll` | 226 | 0.0005 | 0.0087 | 0.0559 | 0.1564 | 0.4% |
| `nn` | 214 | 0.0017 | 0.0867 | 0.2944 | 0.4915 | 3.3% |
| `t0` | 169 | 0.0017 | 0.0834 | 0.4034 | 0.6204 | 1.8% |
| `vv` | 169 | 0.0030 | 0.0845 | 0.3543 | 0.5627 | 1.8% |
| `p0` | 149 | 0.0018 | 0.0294 | 0.1974 | 0.5632 | 1.3% |
| `c0` | 144 | 0.0138 | 0.1391 | 0.4428 | 0.5668 | 1.4% |
| `xx` | 137 | 0.0120 | 0.1385 | 0.3772 | 0.4675 | 2.2% |

## 3. Native surface rate / L2 recall / L2 silence — by configuration

| config | n | mean_msg | any_msg | silence |
| --- | ---: | ---: | ---: | ---: |
| native, l1_only, soft | 1500 | 0.0000 | 0.0% | 100.0% |
| native, all, soft | 1500 | 1.7026 | 62.1% | 37.9% |
| native, all, forced | 1500 | 1.7026 | 62.1% | 37.9% |
| L2, l1_only, soft | 1500 | 0.0000 | 0.0% | 100.0% |
| L2, all, soft | 1500 | 3.0300 | 69.4% | 30.6% |
| L2, all, forced | 1500 | 2.7693 | 71.8% | 28.2% |

## 4. Per-cohort breakdown (`summary.cells`)

| kind | cohort | gop_method | surface_policy | n | mean_msg | any_msg | silence | mean_PER |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| l2 | JA | forced | all | 500 | 3.0440 | 74.0% | 26.0% | 0.4756 |
| l2 | JA | forced | l1_only | 500 | 0.0000 | 0.0% | 100.0% | 0.4756 |
| l2 | JA | soft | all | 500 | 3.3100 | 71.2% | 28.8% | 0.4756 |
| l2 | JA | soft | l1_only | 500 | 0.0000 | 0.0% | 100.0% | 0.4756 |
| l2 | VI | forced | all | 500 | 2.6280 | 69.4% | 30.6% | 0.5256 |
| l2 | VI | forced | l1_only | 500 | 0.0000 | 0.0% | 100.0% | 0.5256 |
| l2 | VI | soft | all | 500 | 2.8700 | 66.8% | 33.2% | 0.5256 |
| l2 | VI | soft | l1_only | 500 | 0.0000 | 0.0% | 100.0% | 0.5256 |
| l2 | ZH | forced | all | 500 | 2.6360 | 72.0% | 28.0% | 0.4003 |
| l2 | ZH | forced | l1_only | 500 | 0.0000 | 0.0% | 100.0% | 0.4003 |
| l2 | ZH | soft | all | 500 | 2.9100 | 70.2% | 29.8% | 0.4003 |
| l2 | ZH | soft | l1_only | 500 | 0.0000 | 0.0% | 100.0% | 0.4003 |
| native | seoul | forced | all | 750 | 1.7933 | 68.3% | 31.7% | 0.1004 |
| native | seoul | forced | l1_only | 750 | 0.0000 | 0.0% | 100.0% | 0.1004 |
| native | seoul | soft | all | 750 | 1.7933 | 68.3% | 31.7% | 0.1004 |
| native | seoul | soft | l1_only | 750 | 0.0000 | 0.0% | 100.0% | 0.1004 |
| native | zeroth_korean | forced | all | 750 | 1.6120 | 55.9% | 44.1% | 0.0165 |
| native | zeroth_korean | forced | l1_only | 750 | 0.0000 | 0.0% | 100.0% | 0.0165 |
| native | zeroth_korean | soft | all | 750 | 1.6120 | 55.9% | 44.1% | 0.0165 |
| native | zeroth_korean | soft | l1_only | 750 | 0.0000 | 0.0% | 100.0% | 0.0165 |

## 5. Qualitative classification of 100 native-surfaced messages

From `scripts/classify_native_surfaced.py` (see `native_surfaced_classified.md` for full rationales):

## Per-utterance bucket (dominant class per utt)

| bucket | n | pct |
| --- | ---: | ---: |
| standard_violation | 77 | 77.0% |
| nonstandard_variation | 20 | 20.0% |
| system_error | 3 | 3.0% |

## Per-message bucket

| bucket | n | pct |
| --- | ---: | ---: |
| standard_violation | 218 | 80.7% |
| nonstandard_variation | 40 | 14.8% |
| system_error | 12 | 4.4% |

## 6. Frame verdict

Three orthogonal effects were collapsed into `native_FP_rate`:

1. Real over-surfacing on native speech.
2. Suppression of legitimate native phonetic variation (the user's challenge — the *frame* was wrong).
3. Total silencing under `l1_only` (L2 silence_rate = 100.0% — cure worse than disease).

Recommended changes:

1. **Replace** the single `native_FP_rate` metric with the three-tuple `(native_surface_rate, L2_recall, L2_silence_rate)` in the regression dashboard.
2. **Restore** `surface_policy=all` (already the S1 decision).  This sweep confirms `l1_only` annihilates L2 recall without doing meaningful discrimination on native.
3. **Tighten** `max_gop_ratio_suppress` to the L2-soft p75 (data-driven) instead of the current pilot-derived 0.75; per-phoneme calibration is available in §2.
4. **Add** a known-variation suppression table inside `bareun_scoring` so the messages classified as `nonstandard_variation` in §5 never surface as errors in the first place.  Track A delivers the table; Track-C/matcher wiring owns the integration.

## 7. Reproducibility

```bash
cd AI && VIRTUAL_ENV= CUDA_VISIBLE_DEVICES=3 \
    uv run python scripts/gop_realogit_sweep.py \
        --l2-per-cohort 500 --native-per-source 750 \
        --out-root outputs/gop-realogit-sweep-2026-05-19

uv run python scripts/classify_native_surfaced.py \
    outputs/gop-realogit-sweep-2026-05-19/native_surfaced_sample100.jsonl \
    --out-jsonl outputs/gop-realogit-sweep-2026-05-19/native_surfaced_classified.jsonl \
    --out-md   outputs/gop-realogit-sweep-2026-05-19/native_surfaced_classified.md

uv run python scripts/render_gop_sweep_report.py \
    --summary outputs/gop-realogit-sweep-2026-05-19/summary.json \
    --classified-md outputs/gop-realogit-sweep-2026-05-19/native_surfaced_classified.md \
    --out docs/gop-realogit-sweep-2026-05-19.md
```
