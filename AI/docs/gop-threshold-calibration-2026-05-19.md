# GOP threshold calibration — 2026-05-19 (Track 5)

Per-phoneme calibration of `bareun_scoring`'s GOP suppression
threshold using a large AIHub L2 + Seoul/Zeroth native sample.  Replaces
the single flat heuristic `max_gop_ratio_suppress=0.75` with a
phoneme-aware lookup that respects each phoneme's natural confusion
structure under the Stage 3 wav2vec2 K-SAMPA model.

Status: **opt-in**.  Default behaviour for `bareun_scoring.diagnose_utterance`
is unchanged.  Enable per-phoneme thresholds by either:

1. Setting `BAREUN_GOP_PHONEME_AWARE=1` in the environment
   (`BAREUN_GOP_PHONEME_THRESHOLDS=<path>` to override the bundled table).
2. Passing `phoneme_threshold_lookup=<PhonemeThresholdLookup>` to
   `diagnose_utterance` directly.

---

## 1. Why per-phoneme

`DEFAULT_MAX_GOP_RATIO_SUPPRESS = 0.75` was tuned heuristically against
the WS6 golden set (90 utt).  The earlier `gop-realogit-sweep-2026-05-19`
showed that 0.75 surfaces a reasonable balance of native-FP vs.
L2-recall, but the *shape* of the GOP-ratio distribution differs
substantially per phoneme:

| Cluster | Examples | Native sub p85 |
|---|---|---:|
| Aspirated/tense stops + glottal | `hh`, `pp`, `ph`, `ye` | 0.21–0.40 |
| Coronal stops/affricates & liquids | `s0`, `ll`, `tt`, `k0`, `p0` | 0.39–0.45 |
| Nasals & glides | `nn`, `ng`, `mm`, `wa`, `we` | 0.46–0.62 |
| Front/central vowels | `ee`, `ii`, `xx`, `aa`, `uu`, `oo` | 0.54–0.70 |

A flat 0.75 is far too tolerant for the first two clusters — when an L2
learner produces `hh→pp` or `ll→nn`, the GOP ratio almost never lands
in the 0.30–0.75 band, so the suppression gate **never fires** for those
phonemes, leaving any noisy substitution decoded by the model as a
diagnosed error.  Conversely, for `oo`, `uu`, `aa` the flat 0.75 is
appropriate — native substitution ratios genuinely cluster around 0.7.

Per-phoneme calibration matches the threshold to each phoneme's
confusion shape.  In the resulting lookup, **89% of K-SAMPA phonemes**
get a stricter (lower) threshold than the 0.75 default.

---

## 2. Procedure

### Sample
- L2: 1,500 utt stratified across `VI`/`ZH`/`JA` cohorts (500/cohort),
  drawn from `AI/datasets/aihub_l2_korean/manifest_pronunciation.v2.jsonl`.
- Native: 5,186 utt stratified across `seoul`/`zeroth_korean`
  (2,645 / 2,541), drawn from
  `AI/data/dataset_build/artifacts/combined/{manifest_val,manifest_test}.jsonl`.

### Pipeline
1. Re-use the cached `(logits, emission_frames, phoneme_tokens)` triple
   from `outputs/gop-realogit-sweep-2026-05-19/cache/` for the 1,500 L2
   + 1,500 native utterances already processed.
2. `scripts/extend_native_cache.py --extra 4000` (V100 GPU 3, batch=1,
   ≈115 s for 3,686 new native utterances) populates the same cache dir.
3. `scripts/calibrate_gop_thresholds.py --sample-meta
   outputs/gop-threshold-calibration-2026-05-19/sample_meta_extended.json`:
   - For every canonical phoneme position (equal + substitute ops),
     compute the GOP ratio
     `canon_post / real_post` at the realized side's emission frame.
   - Group by `(kind, phoneme, op)` and capture the full distribution.
   - For each phoneme `P`:
     - If `n_native_substitute(P) ≥ 30`: threshold = `p85` of
       `native_substitute_ratio[P]`.
     - Else: threshold = `DEFAULT_MAX_GOP_RATIO_SUPPRESS` (= 0.75).
   - Clamp to `[0.30, 1.5]` so a degenerate distribution (e.g.
     near-zero ratios from a phoneme that's almost always wrong) can't
     collapse to 0 (which would suppress *every* substitute op).

### Why p85 of *substitution* ratios — not equal ratios

An "equal" op means the greedy ASR decode matched canonical at that
frame, so `canon_post / real_post = 1.0` by construction; the
distribution is degenerate.  A "substitute" op means greedy decoded a
different token; the GOP ratio then carries real information about
whether the ASR was confident or indifferent.  In native data,
substitutions are dominated by model noise (vocab confusions, boundary
contamination, dialect quirks), so the high-percentile cutoff of that
distribution defines the "ASR-noise plateau" — anything below the
plateau is a genuine learner error worth surfacing.

---

## 3. Result

### TOP-5 threshold drops vs. heuristic 0.75

| Phoneme | New | Δ vs 0.75 | n_native_sub | Interpretation |
|---|---:|---:|---:|---|
| `hh` | 0.300 | −0.450 | 65 | Native /h/ rarely produces a 0.3-ratio false match; previously the wide gate let almost every `hh→X` substitution slip through |
| `yo` | 0.300 | −0.450 | 70 | Diphthong `yo` is unambiguous to wav2vec2 — most native subs are model confusion at <0.27 |
| `ph` | 0.303 | −0.447 | 42 | Aspirated /pʰ/ splits with `pp` only at very low ratios; tighter gate catches genuine substitutions |
| `pp` | 0.317 | −0.433 | 30 | Tense /p͈/ near the floor of native sub ratios |
| `s0` | 0.394 | −0.356 | 97 | Plain /s/ — most native confusions with `ss` land below 0.4 |

### Phonemes essentially unchanged (|Δ| < 0.05)

| Phoneme | Threshold | n_used | Method |
|---|---:|---:|---|
| `aa` | 0.702 | 242 | native_substitute_percentile |
| `kk` | 0.724 | 72 | native_substitute_percentile |
| `yu` | 0.750 | 28 | default_fallback_thin_native |
| `wv` | 0.750 | 27 | default_fallback_thin_native |
| `wi` | 0.750 | 26 | default_fallback_thin_native |
| `xi` | 0.750 | 13 | default_fallback_thin_native |

`aa`/`kk` already sit at the heuristic — confirms 0.75 was reasonable
for those phonemes specifically.  The four `default_fallback` entries
have native substitution n < 30 (most are rare diphthongs); we
intentionally keep them at the heuristic rather than fitting noise.

### Coverage summary

- **32 / 36 K-SAMPA phonemes** got a data-driven threshold from the
  native substitute distribution.
- **4 / 36** stayed on the heuristic default (sample too thin —
  `yu`, `wv`, `wi`, `xi`).
- Mean per-phoneme threshold: **0.541**.  Median: **0.571**.
- **89 %** of phonemes now suppress less aggressively than the flat 0.75
  — i.e. the heuristic was over-suppressing for the majority of the
  K-SAMPA inventory.

Full table: `outputs/gop-threshold-calibration-2026-05-19/report.md`.

---

## 4. Integration

### Artefacts shipped

1. `packages/scoring/src/bareun_scoring/data/phoneme_gop_thresholds.json`
   — bundled with the `bareun-scoring` wheel via
   `[tool.hatch.build.targets.wheel.force-include]`.
2. `AI/data/asr/phoneme_gop_thresholds.json` — mirror for ops/sweep
   tooling that already lives under `AI/data/asr/`.
3. `packages/scoring/src/bareun_scoring/phoneme_thresholds.py` —
   loader + `PhonemeThresholdLookup` dataclass.
4. `diagnose_utterance(..., phoneme_threshold_lookup=...)` — new
   keyword argument.  When `None` (default) and
   `BAREUN_GOP_PHONEME_AWARE=1` is set, the bundled table loads
   automatically; missing-file / malformed-JSON paths fall back
   silently to the flat default (warning logged).

### Runtime cost
- Load time: one JSON parse (~5 ms) the first time a process calls
  `diagnose_utterance` with the env flag set.
- Per-call cost: a single `dict.get()` per substitute op.  No new
  forward passes, no array allocations.  Negligible.

### Roll-out plan

1. **Local & CI**: leave `BAREUN_GOP_PHONEME_AWARE` unset.  Default
   behaviour identical.
2. **Eval bench**: turn it on for the next L2 + native FP sweep so we
   can quantify the recall/FP shift before wider deployment.  Expected
   direction (based on the threshold drops):
   - L2 recall ↑ on aspirated / tense / liquid consonants — these were
     the most over-suppressed phonemes under the flat 0.75.
   - Native FP could rise slightly, but the p85 percentile is by
     construction a 15-% native-FP rate per phoneme — within the
     existing 25-% utt-FP budget.
3. **Production**: gated by an env flag rollout on `core-service` /
   `ai-service` (BE infra).  Roll back is `unset BAREUN_GOP_PHONEME_AWARE`.

---

## 5. Reproducing

```bash
cd AI
# 1. (optional) extend the native cache if you want more sample.
CUDA_VISIBLE_DEVICES=3 uv run --extra ai-demo \
    python scripts/extend_native_cache.py --extra 4000

# 2. compute thresholds + lookup table + report
uv run --extra ai-demo python scripts/calibrate_gop_thresholds.py \
    --sample-meta outputs/gop-threshold-calibration-2026-05-19/sample_meta_extended.json \
    --percentile 0.85 --min-n 30
```

Outputs:

```
packages/scoring/src/bareun_scoring/data/phoneme_gop_thresholds.json   # runtime lookup
data/asr/phoneme_gop_thresholds.json                                   # ops mirror
outputs/gop-threshold-calibration-2026-05-19/distributions.json        # per-phoneme stats
outputs/gop-threshold-calibration-2026-05-19/report.md                 # human report
outputs/gop-threshold-calibration-2026-05-19/sample_meta_extended.json # sample id list
```

Unit tests: `uv run pytest packages/scoring/tests/test_phoneme_thresholds.py -q`.

---

## 6. Open items

- **Validate against next sweep** — re-run `gop_realogit_sweep` with
  `BAREUN_GOP_PHONEME_AWARE=1` and confirm `L2_recall_all_soft` ↑
  without `native_surface_rate_all_soft` blowing past 0.25/utt.
- **L1-aware thresholds** — current table aggregates across all L1s.
  A future iteration could fit `phoneme × L1` thresholds; deferred
  because per-cell sample sizes (e.g. `ph` × `VI`) drop below the
  n ≥ 30 floor for many phonemes.
- **Periodic refresh** — schedule re-calibration after any wav2vec2
  checkpoint swap, since the GOP distributions are model-specific.
