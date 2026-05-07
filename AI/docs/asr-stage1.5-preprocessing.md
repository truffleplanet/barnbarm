# Stage 1.5 — Preprocessing Diagnosis (2026-05-04)

Question: is the val-set audio quality uneven enough to warrant a shared
preprocessing module before fine-tuning?

**Short answer: yes, and the bigger problem is source-mismatch.**

## Evidence

Full val set (6,144 utts, 16-worker run, ~30 s wall) — see
[outputs/asr_diagnosis/val_summary.md](../outputs/asr_diagnosis/val_summary.md)
and per-utt rows in `val_stats.jsonl`.

| metric | p5 | p25 | p50 | p75 | p95 | mean | std |
|---|---:|---:|---:|---:|---:|---:|---:|
| RMS (dBFS) | -41.6 | -35.3 | -29.6 | -24.8 | -17.5 | -29.8 | 7.4 |
| SNR (dB)   | 11.3  | 17.9  | 24.5  | 34.2  | 52.7  | 27.3  | 12.6 |
| duration (s) | 0.6 | 1.2 | 2.3 | 6.2 | 10.8 | 3.9 | 3.4 |

- **Volume spread is 24 dB** between p5 and p95 — that's 16× amplitude
  variance within a single split. Some files are very quiet, others
  near-clipping.
- **SNR spread is 41 dB** — full range from "noisy room" (10 dB) to
  "studio" (50+ dB).

### Source-mismatch (the real story)

| source | count | RMS p50 | RMS IQR | SNR p50 | SNR IQR |
|---|---:|---:|---:|---:|---:|
| seoul         | 4,165 | −31.2 dB | 13.7 | 20.3 dB | 9.1 |
| zeroth_korean | 1,979 | −27.3 dB | 6.9  | 40.7 dB | 15.0 |

Tier breakdown (heuristic: clean ≥ 25 dB SNR, noisy < 15 dB):

| source | clean | mid | noisy |
|---|---:|---:|---:|
| seoul         | 1,006 (24%) | 2,274 (55%) | 885 (21%) |
| zeroth_korean | 1,963 (99%) |    16 (1%)  |   0 (0%)  |

**All 885 noisy utts come from seoul.** Zeroth is effectively studio-clean.
The two corpora occupy disjoint quality regimes — combining them as if
they were drawn from one distribution is a modeling fiction.

## Decisions

### Will do (justified by evidence)

1. **Add `bareun_common.audio` preprocessing module** with:
   - `peak_normalize(audio, target_dbfs=-3)` — bring everything to a
     common headroom; cheap, lossless, fixes the 24 dB volume spread
   - `rms_normalize(audio, target_dbfs=-23)` — alternative to peak,
     more aligned with perceptual loudness
   - Apply to **both train and eval** (decision in plan: never train-only
     normalization)
   - Wire as a config flag, default ON, so we can ablate it
2. **Stratified eval mandatory** going forward. Every Stage ≥ 2 eval
   must report `per_seoul_clean`, `per_seoul_mid`, `per_seoul_noisy`,
   `per_zeroth`. The current `per_by_source` aggregation hides the tier
   effect inside seoul.
   - Tier assignment is already persisted in
     `outputs/asr_diagnosis/val_stats.jsonl` — wire that as a join key
     into the `EvalRecord` builder in Stage 2's training script.
3. **Train-time augmentation as Stage 4 ablation**: random gain
   (±10 dB), mild additive noise. Hypothesis: noisy-tier PER drops
   without hurting clean-tier PER.

### Will NOT do (yet)

- **Aggressive denoising** (RNNoise, Demucs). These risk damaging the
  phoneme cues we're trying to predict. Keep as a Stage 4 fallback if
  noisy-tier PER stays bad after augmentation.
- **Per-source loss weighting**. Plausible (zeroth is 32% of train but
  only 7% of "noisy"), but premature without a real PER baseline.
  Revisit in Stage 3 (data ablation) once we see source-stratified PER.

## Caveats on the SNR estimate

- Percentile-based VAD (top 25% energy = speech, bottom 25% = noise
  floor) is rough. It under-estimates SNR for utterances with little
  silence, and over-estimates when there's a long quiet head/tail.
- For **distribution-level** decisions (this doc), it's adequate — the
  seoul/zeroth gap is too large to be an artifact of the heuristic.
- For **per-utterance** classification (which utt is actually clean vs
  noisy), use silero-vad later if we need higher confidence on edge
  cases.

## Open follow-ups for next stages

- **Stage 2 prerequisite**: implement `bareun_common.audio` preprocessing
  + add `tier` to `EvalRecord`. Without these, the Stage 2 baseline can't
  be properly stratified.
- **Sanity check after Stage 2 baseline**: does noisy-tier PER actually
  trail clean-tier PER by a measurable gap? If not, the volume/SNR
  variance turns out not to bottleneck phoneme recognition (wav2vec2 may
  be more robust than we think) and Stage 4 augmentation can be skipped.
- **Re-run on test split** before final eval (Stage 8) so we report
  per-tier PER on test too — but DO NOT use those numbers for any
  modeling decisions (test is one-shot at the end).

## Files

- Script: [packages/asr/scripts/diagnose_val_audio.py](../packages/asr/scripts/diagnose_val_audio.py)
- Per-utt stats (regenerable, gitignored): `outputs/asr_diagnosis/val_stats.jsonl`
- Auto summary (regenerable, gitignored): `outputs/asr_diagnosis/val_summary.md`
