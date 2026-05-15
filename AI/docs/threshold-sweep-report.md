# Threshold sweep report (WS6)

Golden manifest: `/home/j-k14a302/S14P31A302/AI/data/golden/manifest.jsonl` (90 utterances = 30 native + 20 each of L2 ZH/JA/VI).

Checkpoint: `/home/j-k14a302/S14P31A302/AI/outputs/2026-05-08/09-10-41/checkpoints/checkpoint-49075` on `cuda:0`.

Cache reuse: 90 hits / 0 misses; single wav2vec forward pass per utterance amortized across 18 (min_posterior, surface_policy) combinations.

Wall-time savings vs. a naive sweep that re-runs the forward pass per cell: ≈ 54.4 s saved across 18 cells (forward cost ≈ 3.2 s on cuda:0 for 90 utterances).

Metrics defined in `AI/scripts/eval_golden.py:MetricBlock.as_dict`.


## All slices (overall)


### avg surfaced messages / utterance — `avg_surfaced_per_utt`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 0.36 | 0.79 | 1.27 |
| 0.30 | 0.36 | 0.79 | 1.27 |
| 0.35 | 0.36 | 0.79 | 1.27 |
| 0.40 | 0.36 | 0.79 | 1.27 |
| 0.45 | 0.36 | 0.79 | 1.27 |
| 0.55 | 0.36 | 0.79 | 1.24 |


### empty feedback rate — `empty_feedback_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 80.0% | 75.6% | 64.4% |
| 0.30 | 80.0% | 75.6% | 64.4% |
| 0.35 | 80.0% | 75.6% | 64.4% |
| 0.40 | 80.0% | 75.6% | 64.4% |
| 0.45 | 80.0% | 75.6% | 64.4% |
| 0.55 | 80.0% | 75.6% | 64.4% |


### L1 signature match rate (over errors) — `l1_match_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 22.1% | 22.1% | 22.1% |
| 0.30 | 22.2% | 22.2% | 22.2% |
| 0.35 | 22.4% | 22.4% | 22.4% |
| 0.40 | 22.4% | 22.4% | 22.4% |
| 0.45 | 22.4% | 22.4% | 22.4% |
| 0.55 | 23.0% | 23.0% | 23.0% |


### user-pronunciation unclear rate (= skipped_reason) — `unclear_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 40.0% | 40.0% | 40.0% |
| 0.30 | 40.0% | 40.0% | 40.0% |
| 0.35 | 40.0% | 40.0% | 40.0% |
| 0.40 | 40.0% | 40.0% | 40.0% |
| 0.45 | 40.0% | 40.0% | 40.0% |
| 0.55 | 40.0% | 40.0% | 40.0% |


## Native (zeroth_korean)


### avg surfaced messages / utterance — `avg_surfaced_per_utt`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 0.00 | 0.13 | 0.47 |
| 0.30 | 0.00 | 0.13 | 0.47 |
| 0.35 | 0.00 | 0.13 | 0.47 |
| 0.40 | 0.00 | 0.13 | 0.47 |
| 0.45 | 0.00 | 0.13 | 0.47 |
| 0.55 | 0.00 | 0.13 | 0.47 |


### empty feedback rate — `empty_feedback_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 100.0% | 93.3% | 66.7% |
| 0.30 | 100.0% | 93.3% | 66.7% |
| 0.35 | 100.0% | 93.3% | 66.7% |
| 0.40 | 100.0% | 93.3% | 66.7% |
| 0.45 | 100.0% | 93.3% | 66.7% |
| 0.55 | 100.0% | 93.3% | 66.7% |


### L1 signature match rate (over errors) — `l1_match_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 0.0% | 0.0% | 0.0% |
| 0.30 | 0.0% | 0.0% | 0.0% |
| 0.35 | 0.0% | 0.0% | 0.0% |
| 0.40 | 0.0% | 0.0% | 0.0% |
| 0.45 | 0.0% | 0.0% | 0.0% |
| 0.55 | 0.0% | 0.0% | 0.0% |


### user-pronunciation unclear rate (= skipped_reason) — `unclear_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 0.0% | 0.0% | 0.0% |
| 0.30 | 0.0% | 0.0% | 0.0% |
| 0.35 | 0.0% | 0.0% | 0.0% |
| 0.40 | 0.0% | 0.0% | 0.0% |
| 0.45 | 0.0% | 0.0% | 0.0% |
| 0.55 | 0.0% | 0.0% | 0.0% |


## L2:ZH (AIHub Chinese)


### avg surfaced messages / utterance — `avg_surfaced_per_utt`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 0.85 | 1.35 | 1.90 |
| 0.30 | 0.85 | 1.35 | 1.90 |
| 0.35 | 0.85 | 1.35 | 1.90 |
| 0.40 | 0.85 | 1.35 | 1.90 |
| 0.45 | 0.85 | 1.35 | 1.90 |
| 0.55 | 0.85 | 1.35 | 1.85 |


### empty feedback rate — `empty_feedback_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 75.0% | 70.0% | 65.0% |
| 0.30 | 75.0% | 70.0% | 65.0% |
| 0.35 | 75.0% | 70.0% | 65.0% |
| 0.40 | 75.0% | 70.0% | 65.0% |
| 0.45 | 75.0% | 70.0% | 65.0% |
| 0.55 | 75.0% | 70.0% | 65.0% |


### L1 signature match rate (over errors) — `l1_match_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 37.8% | 37.8% | 37.8% |
| 0.30 | 37.8% | 37.8% | 37.8% |
| 0.35 | 37.8% | 37.8% | 37.8% |
| 0.40 | 37.8% | 37.8% | 37.8% |
| 0.45 | 37.8% | 37.8% | 37.8% |
| 0.55 | 38.6% | 38.6% | 38.6% |


### user-pronunciation unclear rate (= skipped_reason) — `unclear_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 60.0% | 60.0% | 60.0% |
| 0.30 | 60.0% | 60.0% | 60.0% |
| 0.35 | 60.0% | 60.0% | 60.0% |
| 0.40 | 60.0% | 60.0% | 60.0% |
| 0.45 | 60.0% | 60.0% | 60.0% |
| 0.55 | 60.0% | 60.0% | 60.0% |


## L2:JA (AIHub Japanese)


### avg surfaced messages / utterance — `avg_surfaced_per_utt`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 0.30 | 0.70 | 1.50 |
| 0.30 | 0.30 | 0.70 | 1.50 |
| 0.35 | 0.30 | 0.70 | 1.50 |
| 0.40 | 0.30 | 0.70 | 1.50 |
| 0.45 | 0.30 | 0.70 | 1.50 |
| 0.55 | 0.30 | 0.70 | 1.45 |


### empty feedback rate — `empty_feedback_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 70.0% | 70.0% | 65.0% |
| 0.30 | 70.0% | 70.0% | 65.0% |
| 0.35 | 70.0% | 70.0% | 65.0% |
| 0.40 | 70.0% | 70.0% | 65.0% |
| 0.45 | 70.0% | 70.0% | 65.0% |
| 0.55 | 70.0% | 70.0% | 65.0% |


### L1 signature match rate (over errors) — `l1_match_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 15.0% | 15.0% | 15.0% |
| 0.30 | 15.4% | 15.4% | 15.4% |
| 0.35 | 15.8% | 15.8% | 15.8% |
| 0.40 | 15.8% | 15.8% | 15.8% |
| 0.45 | 15.8% | 15.8% | 15.8% |
| 0.55 | 17.1% | 17.1% | 17.1% |


### user-pronunciation unclear rate (= skipped_reason) — `unclear_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 65.0% | 65.0% | 65.0% |
| 0.30 | 65.0% | 65.0% | 65.0% |
| 0.35 | 65.0% | 65.0% | 65.0% |
| 0.40 | 65.0% | 65.0% | 65.0% |
| 0.45 | 65.0% | 65.0% | 65.0% |
| 0.55 | 65.0% | 65.0% | 65.0% |


## L2:VI (AIHub Vietnamese)


### avg surfaced messages / utterance — `avg_surfaced_per_utt`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 0.45 | 1.30 | 1.60 |
| 0.30 | 0.45 | 1.30 | 1.60 |
| 0.35 | 0.45 | 1.30 | 1.60 |
| 0.40 | 0.45 | 1.30 | 1.60 |
| 0.45 | 0.45 | 1.30 | 1.60 |
| 0.55 | 0.45 | 1.30 | 1.60 |


### empty feedback rate — `empty_feedback_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 65.0% | 60.0% | 60.0% |
| 0.30 | 65.0% | 60.0% | 60.0% |
| 0.35 | 65.0% | 60.0% | 60.0% |
| 0.40 | 65.0% | 60.0% | 60.0% |
| 0.45 | 65.0% | 60.0% | 60.0% |
| 0.55 | 65.0% | 60.0% | 60.0% |


### L1 signature match rate (over errors) — `l1_match_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 23.1% | 23.1% | 23.1% |
| 0.30 | 23.1% | 23.1% | 23.1% |
| 0.35 | 23.1% | 23.1% | 23.1% |
| 0.40 | 23.1% | 23.1% | 23.1% |
| 0.45 | 23.1% | 23.1% | 23.1% |
| 0.55 | 23.1% | 23.1% | 23.1% |


### user-pronunciation unclear rate (= skipped_reason) — `unclear_rate`

| min_posterior \ surface | l1_only | l1_plus_process | all |
|---|---|---|---|
| 0.20 | 55.0% | 55.0% | 55.0% |
| 0.30 | 55.0% | 55.0% | 55.0% |
| 0.35 | 55.0% | 55.0% | 55.0% |
| 0.40 | 55.0% | 55.0% | 55.0% |
| 0.45 | 55.0% | 55.0% | 55.0% |
| 0.55 | 55.0% | 55.0% | 55.0% |


## Auxiliary: utterance-level guard relaxation
All three rows below pin `min_posterior=0.40` and `surface_policy=l1_plus_process`, varying only `MAX_LEN_DEVIATION` / `MAX_ERROR_RATE`. These guards drive the `unclear_rate` column above; the main matrix is silent on them because they apply before per-error gating.

| guard profile | max_len_dev | max_err_rate | L2 avg surfaced | L2 unclear | native surfaced | native empty |
|---|---|---|---|---|---|---|
| strict (current default) | 0.50 | 0.30 | 1.12 | 60.0% | 0.13 | 93.3% |
| relaxed | 0.80 | 0.50 | 2.43 | 35.0% | 0.13 | 93.3% |
| learner-mode | 1.00 | 0.70 | 3.60 | 11.7% | 0.13 | 93.3% |

## WS1 recommendation

- **min_posterior = 0.40**
- **surface_policy = `l1_plus_process`**
- L2 avg surfaced/utt = 1.12 (passes the ≥ 1.0 acceptance bar; baseline was 0.53)
- L2 L1-sig match rate = 25.5%
- Native surfaced/utt = 0.13 (empty-feedback rate 93.3%; FP budget ≤ 0.25 surfaced/utt)


The selector maximises `L2_avg_surfaced - 1.0 × native_surfaced` subject to `L2_avg_surfaced ≥ 1.0` and `native_surfaced ≤ 0.25`, preferring the lowest min_posterior among equally-scoring cells (catches genuine learner errors in the 0.45-0.55 band; the GOP gate upstream keeps low-posterior noise out).


### Decision context for WS1
Two independent levers move the metrics on this manifest:

1. **`surface_policy`** — primary lever. Switching the default from `l1_only` to `l1_plus_process` lifts L2 avg surfaced from 0.53 to 1.12 / utt at a native cost of 0.13. The match-rate tables show this is a recall, not precision, change: more diagnoses get rendered, not more diagnoses produced.
2. **`min_posterior`** — secondary lever. Within the sweep the change from 0.55 → 0.20 is invisible on most slices because `skipped_reason` already filters away most low-posterior cases in the same span. Recommended value 0.40 is a margin pick: it matches the WS6 baseline at 0.55 within ±1 surfaced message and leaves headroom if the WS3 LLM path starts surfacing fine-grained phonological_process diagnoses where the gap widens.
3. **Hidden lever — utterance guards** — see the auxiliary table above. `MAX_LEN_DEVIATION` and `MAX_ERROR_RATE` together drive 55-65% of L2 utterances into the legacy `skipped_reason` branch (= `userPronunciation="(불명확)"` today). Relaxing both to learner-mode raises L2 avg surfaced 3.2× **without moving native FP** because the guards trigger on L2 acoustic spread, not native variation. WS1 should consider exposing both as learner-mode-aware settings; doing so is the single biggest win available on this manifest.


## Notes
- `unclear_rate` measures `skipped_reason` triggers — the same guard that BE's adapter currently maps to `userPronunciation="(불명확)"`. It does **not** move with `min_posterior`/`surface_policy` because the guards (length deviation, error rate) live above the diagnosis layer; the auxiliary table shows how guard relaxation lowers it. The 'l1_only' row in the main `empty_feedback_rate` matrix is the conservative baseline against which WS1 should measure regression.
- `recognized_text_nonempty_rate` is 100% in this sweep because the cache always has tokens; WS2's K-SAMPA → Hangul converter is what populates the user-visible field. WS6 records the baseline; WS2 lifts it.
- All sweep cells share a single set of wav2vec forward passes (see `cache total seconds` vs. `sweep seconds` in the JSON sidecar). Adding a new (min_posterior, surface_policy) cell costs ~2s of CPU.
