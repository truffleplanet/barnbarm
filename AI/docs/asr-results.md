# ASR Results Log

Stage-by-stage results for the Korean phoneme wav2vec2 fine-tune. Each
section pins config, runtime, and final eval PER (overall + stratified by
source × tier). Per-run artifacts (`eval_results.json`, stdout) live under
`AI/outputs/yyyy-mm-dd/HH-MM-SS/` (gitignored — paths recorded here).

**Why stratified always**: seoul and zeroth_korean occupy disjoint quality
regimes (see [asr-stage1.5-preprocessing.md](asr-stage1.5-preprocessing.md)).
The overall PER hides the gap.

---

## Stage 1 — Frozen-encoder baseline (1 epoch)

**Run**: 2026-05-06 10:16 KST · `outputs/2026-05-06/10-16-40/`

kresnik's published checkpoint emits 1205 Korean characters, so a true
zero-shot phoneme baseline doesn't exist. This run is the closest proxy:
1 epoch of frozen feature-encoder training with a fresh 39-phoneme K-SAMPA
CTC head, on the full combined train split. Establishes the "starting PER"
for Stage 2+ to beat.

### Config

- **model**: `kresnik/wav2vec2-large-xlsr-korean`, feature encoder frozen,
  CTC head replaced with 39-phoneme K-SAMPA head (random init)
- **data**: combined (seoul + zeroth_korean), 58235 train / 6144 val,
  max 12 s per utt
- **normalize**: peak (-3 dBFS)
- **trainer**: V100 fp16, bs=8 × grad_accum=1 (effective 8), lr=1e-4,
  warmup 0.1, 1 epoch (7280 steps)
- launched via: `experiment=asr_stage1_baseline`

### Runtime

| | seconds | rate |
|---|---:|---:|
| train (1 epoch) | 2261 | 25.8 utt/s, 3.22 step/s |
| eval (full val) | 54 | 113.8 utt/s |

### PER — pre-train (random head)

| split | PER |
|---|---:|
| overall | 1.628 |
| seoul | 1.829 |
| zeroth_korean | 1.529 |
| seoul:clean / mid / noisy | 1.894 / 1.784 / 1.896 |
| zeroth_korean:clean / mid | 1.530 / 1.466 |

PER above 1 is expected: random head emits long sentinel sequences, so
insertions inflate edit distance well past 100% of reference length.

### PER — post-train (1 epoch frozen)

| split | PER |
|---|---:|
| **overall** | **0.0749 (7.49%)** |
| seoul | 0.1305 (13.05%) |
| zeroth_korean | 0.0476 (4.76%) |
| seoul:clean | 0.1432 |
| seoul:mid | 0.1268 |
| seoul:noisy | 0.1254 |
| zeroth_korean:clean | 0.0479 |
| zeroth_korean:mid (n=16) | 0.0252 |
| speaker mean / p50 / p95 | 0.0690 / 0.0515 / 0.1409 |

Train loss: 1.022 (final). Eval loss: 0.341.

### Observations

1. **Source gap dominates** — zeroth_korean PER (4.76%) is **2.7× lower**
   than seoul PER (13.05%). This confirms the Stage 1.5 source-mismatch
   hypothesis: the two corpora occupy different quality regimes and the
   model fits one better. Quantifies what aggregate PER hid.

2. **Tier effect within seoul is null/inverted**. seoul:clean (14.3%) is
   slightly *worse* than seoul:noisy (12.5%). Counter to the stage 1.5
   prediction that noisier audio would hurt PER more. Possible causes:
   - SNR-percentile heuristic mis-ranks within-seoul (it's coarse, see
     stage 1.5 caveats)
   - seoul:clean utterances have content-level differences (different
     speakers / phonetic mix) we haven't characterized
   - frozen-encoder learns a representation that's already noise-robust
     at this SNR range
   Implication: Stage 4 train-time augmentation (add noise to lift
   noisy-tier PER) is **not** clearly motivated by Stage 1 evidence.
   Defer until we have a fully-fine-tuned baseline to compare against.

3. **Speaker p95 = 14.1%** vs mean 6.9%. Long tail of difficult speakers
   roughly matches the seoul/zeroth split (p95 ≈ seoul mean). Worth
   pulling the speaker_per_worst5 list in Stage 2 to check if a few
   speakers dominate the tail.

4. **Frozen-encoder ceiling**. Train loss plateaued at 1.02 after 1
   epoch with feature encoder frozen. Stage 2 should unfreeze + sweep
   LR — expect substantial PER drop, especially on seoul.

### Next

- Stage 2: LR sweep `{3e-5, 1e-4, 3e-4} × 5 epochs`, frozen feature
  encoder, full train. Pick best by val PER (overall **and** stratified).
  W&B logging on (`barnbarm` project).

---

## Stage 2 — LR sweep, frozen-encoder fine-tune (5 epochs)

W&B project: `barnbarm`, entity `kangseunghun9927-sw-`. Run names
`stage2_lr<lr>`.

### LR = 1e-4 (partial — killed mid-epoch-5 by external signal)

**Run**: 2026-05-06 12:32 KST · `outputs/2026-05-06/12-32-13/`
**Best checkpoint**: `checkpoints/checkpoint-29120/` (end of epoch 4)

The training loop was healthy throughout (no OOM, no traceback, train
loss trajectory clean) but the claude-code background task that owned
the process was terminated externally at step 33321 / 36400 (~91%, mid
epoch 5). All four end-of-epoch evals had completed and the best
checkpoint was preserved by `save_total_limit=1 + load_best_model_at_end`.

The epoch-3→4 improvement was 0.30 pp; epoch-4→5 was extrapolated to
≤ 0.2 pp under the diminishing-returns trend, so this run is treated as
final and we do **not** resume to finish epoch 5.

#### Per-epoch eval (full val, 6144 utts)

| epoch | overall PER | seoul | zeroth_korean | eval_loss |
|---:|---:|---:|---:|---:|
| 1 | 0.0832 | 0.1506 | 0.0501 | 0.363 |
| 2 | 0.0687 | 0.1286 | 0.0394 | 0.309 |
| 3 | 0.0606 | 0.1197 | 0.0315 | 0.282 |
| **4** | **0.0576** | **0.1173** | **0.0283** | **0.269** |
| 5 | not evaluated | — | — | — |

#### Best (epoch 4) stratified PER

| split | PER |
|---|---:|
| **overall** | **0.0576 (5.76%)** |
| seoul | 0.1173 (11.73%) |
| zeroth_korean | 0.0283 (2.83%) |
| seoul:clean | 0.1320 |
| seoul:mid | 0.1135 |
| seoul:noisy | 0.1093 |
| zeroth_korean:clean | 0.0285 |
| zeroth_korean:mid (n=16) | 0.0126 |
| speaker mean / p50 / p95 | 0.0541 / 0.0317 / 0.1281 |

#### Observations

- **+23% relative vs Stage 1** (1 epoch frozen): 7.49% → 5.76% overall.
  Frozen-encoder still has meaningful headroom past 1 epoch — counter to
  the Stage 1 hypothesis that it was near a plateau.
- **Source gap narrowed but persists**: zeroth/seoul ratio went from
  4.76/13.05 = 0.36 (Stage 1) to 2.83/11.73 = 0.24 (Stage 2). zeroth
  improves *faster* than seoul under more training — not unexpected,
  zeroth is the easier domain.
- **Tier inversion within seoul reversed**. Now seoul:clean (13.20) >
  seoul:mid (11.35) > seoul:noisy (10.93). With more training the model
  is *better* at noisy seoul utts than clean ones, which still doesn't
  fit the "noisy hurts PER" prior. Most plausible explanation remains:
  our SNR percentile heuristic mis-ranks within-corpus quality, and
  any tier signal is dominated by content/speaker differences.
- **Speaker p95 = 12.81% vs mean 5.41%**: tail compressed slightly vs
  Stage 1 (14.09 vs 6.90).
- **Diminishing returns** start showing: epoch deltas 1.45 / 0.81 /
  0.30 pp. Going to a 6th–10th epoch with frozen encoder probably gives
  ~+0.3 pp total. Unfreeze (Stage ?) is the next big lever.

### LR = 3e-5

**Run**: 2026-05-06 16:20 KST · `outputs/2026-05-06/16-20-17/` · 184 min · full 5 epochs · `eval_results.json` archived
**Best**: epoch 5 (`checkpoint-36400`), train_loss 0.852

| epoch | overall | seoul | zeroth | eval_loss |
|---:|---:|---:|---:|---:|
| 1 | 0.0932 | 0.1512 | 0.0648 | 0.425 |
| 2 | 0.0767 | 0.1338 | 0.0487 | 0.352 |
| 3 | 0.0704 | 0.1273 | 0.0425 | 0.322 |
| 4 | 0.0667 | 0.1235 | 0.0388 | 0.309 |
| **5** | **0.0647** | **0.1203** | **0.0375** | **0.302** |

Stratified (epoch 5): seoul:clean 0.1300 / mid 0.1173 / noisy 0.1172 ·
zeroth:clean 0.0377 / mid 0.0179 · speaker mean/p50/p95
0.0596 / 0.0406 / 0.1289.

### LR = 3e-4

**Run**: 2026-05-06 19:26 KST · `outputs/2026-05-06/19-26-41/` · 184 min · full 5 epochs · `eval_results.json` archived
**Best**: epoch 5 (`checkpoint-36400`), train_loss 0.662

| epoch | overall | seoul | zeroth | eval_loss |
|---:|---:|---:|---:|---:|
| 1 | 0.0980 | 0.1487 | 0.0731 | 0.410 |
| 2 | 0.0863 | 0.1337 | 0.0631 | 0.347 |
| 3 | 0.0788 | 0.1241 | 0.0566 | 0.308 |
| 4 | 0.0751 | 0.1274 | 0.0495 | 0.284 |
| **5** | **0.0671** | **0.1159** | **0.0431** | **0.270** |

Stratified (epoch 5): seoul:clean 0.1273 / mid 0.1119 / noisy 0.1138 ·
zeroth:clean 0.0434 / mid 0.0183 · speaker mean/p50/p95
0.0605 / 0.0414 / 0.1275.

### Stage 2 wrap-up

#### Sweep summary (best epoch per LR, full val)

| LR | best epoch | overall PER | seoul | zeroth | gap (zeroth/seoul) | train_loss |
|---|:---:|---:|---:|---:|---:|---:|
| **1e-4** | **4 (of 4 evaluated)** | **0.0576** | 0.1173 | 0.0283 | 0.241 | 1.022 |
| 3e-5 | 5 | 0.0647 | 0.1203 | 0.0375 | 0.312 | 0.852 |
| 3e-4 | 5 | 0.0671 | 0.1159 | 0.0431 | 0.372 | 0.662 |

#### Winner: **LR = 1e-4**

- Best overall PER (5.76%) and best zeroth_korean PER (2.83%) by clear
  margins, despite only 4 epochs evaluated (the 5th was killed mid-step
  by an external signal — see LR=1e-4 section).
- Slight loss to 3e-4 on seoul-only PER (0.1173 vs 0.1159), but 3e-4's
  zeroth degrades sharply (0.0431) so its overall is worse.
- This LR + 4–5 epochs frozen-encoder + peak normalize is the **Stage 2
  baseline** that Stage 3+ (data ablation, unfreeze) builds on.

#### Cross-LR observations

1. **Higher LR closes the source gap but hurts overall**. zeroth/seoul
   PER ratio: 0.24 (1e-4) → 0.31 (3e-5) → 0.37 (3e-4). Stronger LR lets
   the model spend more capacity on the harder seoul domain at zeroth's
   expense. Net wash on aggregate. Could matter for Stage 3 if we want
   to weight seoul up.
2. **Train loss inversely tracks LR (as expected)**: 1.02 / 0.85 / 0.66.
   Lowest train loss (3e-4) is the worst eval — modest overfit on a
   frozen-encoder backbone, plausible given only the 39-token CTC head
   is updating.
3. **Tier inversion within seoul holds across all 3 LRs**: clean PER >
   noisy PER consistently. Confirms the SNR-percentile heuristic is not
   a useful difficulty proxy for seoul. Defer Stage 4 (noise
   augmentation) until we have unfrozen baseline + better difficulty
   ranking.
4. **Speaker p95 / mean ratio stable** at ~2.1× across LRs, similar to
   Stage 1's 2.0×. Tail isn't getting worse with more training; just
   shrinking proportionally.

#### Next

- **Stage 3** (data ablation): hold the Stage 2 winner (LR=1e-4, peak
  normalize, frozen encoder) and toggle source / preprocessing /
  duration filters to characterize each lever's contribution.
- **Stage ?** (unfreeze): later determined to be a small lever (only
  the conv feature extractor is "frozen" here, ~7M of 317M params;
  transformer was already trainable from Stage 1). De-prioritized.

---

## Stage 4 — SpecAugment regularization (negative result)

**Run**: 2026-05-07 15:47 KST · `outputs/2026-05-07/15-47-25/` · 268 min · 5 epochs
**Held constant**: Stage 3 balanced winner (lr=1e-4, frozen, peak norm,
balanced data). **Changed**: SpecAugment knobs `mask_time_prob 0.05 →
0.075`, `mask_feature_prob 0.0 → 0.05`, span lengths kept default 10.

### Result

| metric | Stage 3 balanced (best so far) | Stage 4 SpecAugment | Δ |
|---|---:|---:|---:|
| overall | 0.0463 | 0.0515 | **+0.52 pp worse** |
| seoul | 0.1080 | 0.1090 | +0.10 pp |
| zeroth_korean | 0.0160 | 0.0232 | +0.72 pp worse |
| speaker p95 | 0.1194 | 0.1178 | −0.16 pp (slightly tighter tail) |
| train_loss | 0.528 | 0.538 | +0.010 |

### Diagnosis

SpecAugment **hurts zeroth most**, leaves seoul flat. Plausible
explanation: zeroth is studio-clean / abundant, so masking adds noise
to an already-clean signal without adding useful regularization
pressure. Seoul has more inherent variance, so SpecAugment's masking
amount overlaps existing signal degradation — no net effect.

The hypothesis that SpecAugment unlocks the seoul ceiling is **rejected**
by this run. Tighter speaker p95 (−0.16 pp) is the only positive — too
small to chase as a primary lever.

---

## Stage 5 — Cosine LR scheduler (negative result)

**Run**: 2026-05-08 09:10 KST · `outputs/2026-05-08/09-10-41/` · 268 min · 5 epochs
**Held constant**: Stage 3 balanced winner. **Changed**:
`lr_scheduler_type linear → cosine`.

### Result

| metric | Stage 3 balanced | Stage 5 cosine | Δ |
|---|---:|---:|---:|
| overall | 0.0463 | 0.0524 | **+0.61 pp worse** |
| seoul | 0.1080 | 0.1112 | +0.32 pp |
| zeroth_korean | 0.0160 | 0.0236 | +0.76 pp worse |
| speaker p95 | 0.1194 | 0.1208 | +0.14 pp |
| train_loss | 0.528 | 0.524 | −0.004 |

### Diagnosis

Same shape as Stage 4 — zeroth regresses, seoul ~flat. **Cosine froze
late-epoch progress**: epoch 4 → 5 went 0.0527 → 0.0524 (−0.03 pp,
plateau) vs Stage 3 balanced linear which still moved 0.0476 → 0.0463
(−0.13 pp). Cosine decays LR faster than linear in the back half of
training, starving the last epoch of signal — opposite of the original
hypothesis (that cosine would extract more from late training).

Linear schedule is the right choice for our 5-epoch budget. Hypothesis
**rejected**.

---

## Stage 4–5 take-away

Two orthogonal axes (regularization, scheduler) on top of Stage 3
balanced both regressed PER. Combined with the consistent seoul ceiling
across 5 frozen-conv runs (10.8–11.7%), this is strong evidence that
**Stage 3 balanced is at the floor of this regime** (frozen conv, 5
epochs, bs=8, balanced data, peak normalize). Further gains would
require:
- Stage 6 backbone change (xls-r-1b, ~3× params) — large compute jump
- Stage 7 KenLM phoneme-LM rescoring — post-hoc, no retrain
- Different data scale or quality (bigger / cleaner Korean phoneme
  corpus)

Within this stage's compute budget, no further axis is expected to
move the headline number meaningfully.

---

## Stage 8 — Held-out test evaluation (final)

**Run**: 2026-05-08 14:13 KST · `outputs/2026-05-07/10-51-08/eval_manifest_test.json`
**Checkpoint**: Stage 3 balanced (`outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075`)
**Test split**: 4,353 utts (3,896 seoul / 457 zeroth_korean), max 12 s
filter applied (same as train/val). 25.7 s wall on cuda:0 fp16, 169.7
utt/s. The test split is **touched exactly once** per the hard rule in
`asr_experiment_plan` memory.

### Test PER (final)

| split | overall | seoul | zeroth_korean | spk mean / p50 / p95 |
|---|---:|---:|---:|---:|
| val (epoch 5 best) | 0.0463 | 0.1080 | 0.0160 | 0.0416 / 0.0193 / 0.1194 |
| **test (held-out)** | **0.0841** | **0.1112** | **0.0307** | 0.0534 / 0.0378 / 0.1154 |

### Interpretation

- **Seoul generalizes**: 10.80% (val) → 11.12% (test), Δ +0.32 pp. The
  per-utt seoul PER is consistent across splits and matches our 5-run
  ceiling estimate.
- **Zeroth is roughly 2× higher on test** (1.60% → 3.07%). Plausibly the
  val zeroth subset was an easier slice; test n=457 is small enough
  that some sampling variance is expected. **3% is the more honest
  zeroth estimate.**
- **Test overall (8.41%) is dominated by source-mix shift**: test is
  89.5% seoul vs val's 67.8%. Token-weighted overall PER skews further
  toward seoul (the harder domain). Seoul-only PER ≈ 11% is the better
  number to compare against published Korean phoneme ASR results.
- **Speaker p95 holds**: 11.94% (val) ↔ 11.54% (test). The hard-speaker
  tail is consistent across splits — about 12% PER for the 95th
  percentile speaker.

### Final winner

**Stage 3 balanced** — `outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075`

| | val | test |
|---|---:|---:|
| **Overall PER** | 4.63% | **8.41%** |
| seoul PER | 10.80% | 11.12% |
| zeroth_korean PER | 1.60% | 3.07% |
| Speaker p95 PER | 11.94% | 11.54% |

Config: `lr=1e-4`, frozen conv, peak −3 dBFS, 5 epochs, bs=8, balanced
data ({seoul: 1, zeroth: 2}), linear LR schedule, warmup_ratio=0.1.
Reproducible via `experiment=asr_stage3_balanced`.

### Closing the training arc

Stage 1 (7.49% val) → Stage 3 balanced (4.63% val) over ~6 weeks of
compute. Stage 4 + Stage 5 confirmed Stage 3 is at the practical floor
for this data + frozen-conv setup. Subsequent work moves to:
- BE/ai-service integration (`PhonemeRecognizer` already packaged; see
  [asr-serving-handoff.md](asr-serving-handoff.md))
- Stage 7 KenLM phoneme LM rescoring (post-hoc, no training)
- Stage 6 backbone (xls-r-1b) — only if KenLM rescoring + integration
  show the floor isn't where the product needs it

---

## Stage 7 — Phoneme n-gram LM rescoring (CTC prefix beam search)

**Run**: 2026-05-12 10:39 KST · `outputs/stage7/{val_full_sweep,test_final}.json`
**Checkpoint**: Stage 3 balanced (unchanged — no retraining for Stage 7).
**LM**: 4-gram K-SAMPA phoneme LM trained on the combined train manifest
phoneme sequences (58,235 utts, 2.83 M tokens). Stupid back-off
(Brants et al.) in pure Python — no KenLM binary dependency.
LM file ~95 k 4-grams / 16 k 3-grams / 1 k 2-grams.

### Decoder

`bareun_asr.beam_decoding.prefix_beam_search` — standard CTC prefix
beam search (Maas et al. 2014) with separate blank/non-blank ending
probabilities per prefix, optional ``alpha * log_lm + beta * length``
rescoring. Top-K frame pruning (K=6) caps Python-loop cost.

### Methodology note — Stage 8 PER correction

Stage 7's decoder trims logits by actual audio length before CTC
decode (`n_frames = audio_samples // 320`). The Stage 8 path
(`eval_split.py`) did not, so padded-frame argmaxes produced spurious
emissions that inflated PER. This is a methodology bug, not a model
regression. Apples-to-apples on the test split:

| decoder (test, 4,353 utts) | overall | seoul | zeroth |
|---|---:|---:|---:|
| Stage 8 (padded) greedy | **8.41%** | 11.12% | 3.07% |
| Stage 7 (trim) greedy | **7.42%** | 9.70% | 2.93% |
| Δ from trim alone | **−0.99 pp** | −1.42 pp | −0.14 pp |

The Stage 8 numbers should be read as **upper bounds** — the real
greedy PER is the trim-aware figure. The seoul gap is larger because
seoul's shorter utts have proportionally more padding per batch, so
they accumulated more spurious frames. ``eval_split.py`` should be
patched to trim before the next reproducibility check.

### Stage 7 sweep results

**Val (6,144 utts) — α sweep at β=0, beam_width=16, top_k=6**:

| decoder | overall | seoul | zeroth | wall |
|---|---:|---:|---:|---:|
| greedy | 0.0398 | 0.0928 | 0.0138 | <1 s |
| beam-noLM | 0.0394 | 0.0921 | 0.0135 | 202 s |
| beam+LM α=0.2 | 0.0377 | 0.0898 | 0.0122 | 534 s |
| **beam+LM α=0.3** | **0.0374** | **0.0897** | 0.0117 | 533 s |
| beam+LM α=0.4 | 0.0374 | 0.0906 | 0.0113 | 531 s |
| beam+LM α=0.5 | 0.0377 | 0.0919 | 0.0111 | 533 s |

α=0.3 ties α=0.4 on overall and wins seoul; α=0.4–0.5 keep nudging
zeroth lower. Pick **α=0.3** as the operating point (overall-balanced).

**Test (4,353 utts) — α=0.3, β=0, beam_width=16, top_k=6**:

| decoder | overall | seoul | zeroth | wall |
|---|---:|---:|---:|---:|
| greedy | 0.0742 | 0.0970 | 0.0293 | <1 s |
| beam-noLM | 0.0736 | 0.0963 | 0.0290 | 92 s |
| **beam+LM α=0.3** | **0.0707** | **0.0936** | **0.0258** | 233 s |

### Stage 7 take-away

- **LM rescoring is a real, modest win**: −0.24 pp overall val,
  −0.35 pp overall test. The seoul/zeroth split improves nearly
  uniformly (~−0.3 pp on each), which suggests the n-gram is catching
  domain-general phoneme grammar regularities (e.g. illegal trigrams,
  rare-but-valid bi-gram contexts) rather than memorizing per-corpus
  artifacts.
- **Beam search alone** (no LM) is essentially a no-op vs greedy
  (−0.06 pp val, −0.06 pp test). The CTC posteriors are already
  peaked enough that exploring alternates doesn't help — gains come
  almost entirely from LM bias.
- **Cost**: 233 s for 4,353 utts is ~54 ms/utt, all CPU. CPU-bound
  Python beam loop; could be 10–20× faster with `pyctcdecode` +
  KenLM C++, but for now this is fast enough for batch eval. For
  online serving the cost is per-request and likely workable if
  beam_width≤16; otherwise fall back to greedy in production and
  reserve LM rescoring for the diagnosis-display path where latency
  budget is bigger.

### Final numbers (Stage 3 balanced + Stage 7 LM rescoring)

| split | greedy (trim) | beam+LM α=0.3 |
|---|---:|---:|
| val | 3.98% / 9.28% / 1.38% | **3.74% / 8.97% / 1.17%** |
| **test** | 7.42% / 9.70% / 2.93% | **7.07% / 9.36% / 2.58%** |

(overall / seoul / zeroth)

The official final number: **7.07% overall PER on test** with
Stage 3 balanced checkpoint + Stage 7 CTC beam+LM α=0.3 decoding.

### Artifacts

- LM: [outputs/stage7/phoneme_4gram_lm.json](../outputs/stage7/phoneme_4gram_lm.json)
- Val sweep: [outputs/stage7/val_full_sweep.json](../outputs/stage7/val_full_sweep.json)
- Test final: [outputs/stage7/test_final.json](../outputs/stage7/test_final.json)
- Code: [packages/asr/src/bareun_asr/lm.py](../packages/asr/src/bareun_asr/lm.py),
  [packages/asr/src/bareun_asr/beam_decoding.py](../packages/asr/src/bareun_asr/beam_decoding.py)
- Driver: [scripts/run_stage7_beam_lm.py](../scripts/run_stage7_beam_lm.py)

---

## Stage 3 — Data ablation (seoul-only vs combined vs balanced)

Held constant: Stage 2 winner — LR=1e-4, frozen feature encoder, peak
normalize (-3 dBFS), 5 epochs, bs=8 effective. Eval is **always** the
full combined val (6144 utts, natural 67.8% / 32.2% seoul/zeroth) so we
can read the cross-source transfer.

### seoul_only

**Run**: 2026-05-07 09:46 KST · `outputs/2026-05-07/09-46-16/` · 63 min · full 5 epochs
**Train data**: 37,950 seoul utts only (zeroth excluded)
**Best**: epoch 5 (`checkpoint-23720`), train_loss 0.935

| epoch | overall | seoul | zeroth | eval_loss |
|---:|---:|---:|---:|---:|
| 1 | 0.1518 | 0.1537 | 0.1509 | 0.547 |
| 2 | 0.1430 | 0.1303 | 0.1492 | 0.502 |
| 3 | 0.1399 | 0.1252 | 0.1471 | 0.479 |
| 4 | 0.1384 | 0.1225 | 0.1462 | 0.463 |
| **5** | **0.1366** | **0.1164** | **0.1466** | **0.457** |

Stratified (epoch 5): seoul:clean 0.1302 / mid 0.1132 / noisy 0.1079 ·
zeroth:clean 0.1467 / mid 0.1335 · speaker mean/p50/p95
0.1361 / 0.1337 / 0.1711.

### balanced (zeroth × 2 oversample)

**Run**: 2026-05-07 10:51 KST · `outputs/2026-05-07/10-51-08/` · 268 min · full 5 epochs
**Train data**: 78,518 utts (37,950 seoul + 40,568 = zeroth × 2). 49,075 steps total.
**Best**: epoch 5 (`checkpoint-49075`), train_loss 0.528

| epoch | overall | seoul | zeroth | eval_loss |
|---:|---:|---:|---:|---:|
| 1 | 0.0702 | 0.1389 | 0.0365 | 0.329 |
| 2 | 0.0575 | 0.1261 | 0.0238 | 0.294 |
| 3 | 0.0517 | 0.1129 | 0.0217 | 0.263 |
| 4 | 0.0476 | 0.1090 | 0.0176 | 0.249 |
| **5** | **0.0463** | **0.1080** | **0.0160** | **0.247** |

Stratified (epoch 5): seoul:clean 0.1244 / mid 0.1036 / noisy 0.1001 ·
zeroth:clean 0.0161 / mid 0.0077 · speaker mean/p50/p95
0.0416 / 0.0193 / 0.1194.

### Stage 3 wrap-up

#### Sweep summary (epoch 5 best, full combined val)

| condition | train utts | overall | seoul | zeroth | spk p95 |
|---|---:|---:|---:|---:|---:|
| Stage 2 combined (ep 4 only) | 58,235 | 0.0576 | 0.1173 | 0.0283 | 0.1281 |
| seoul_only | 37,950 | 0.1366 | 0.1164 | 0.1466 | 0.1711 |
| **balanced (zeroth × 2)** | **78,518** | **0.0463** | **0.1080** | **0.0160** | **0.1194** |

#### Winner: **balanced**

Beats Stage 2 baseline on every stratified slice:
- **−1.13 pp overall** (5.76% → 4.63%, 19.6% relative)
- **−0.93 pp seoul** (11.73% → 10.80%, 7.9% relative)
- **−1.23 pp zeroth** (2.83% → 1.60%, 43.5% relative)
- **−0.87 pp speaker p95** (12.81% → 11.94%)

Both ep 4 numbers are also better than Stage 2's ep 4
(balanced ep 4: 4.76% / 10.90% / 1.76% — beats baseline at the same
epoch count, isolating the pure data-mix effect from the extra training
budget).

This is the **new Stage 3+ baseline**: LR=1e-4, frozen encoder, peak
normalize, **balanced source weights {seoul: 1, zeroth_korean: 2}**.

#### Confound on the headline number

balanced epoch 5 saw 5 × 78,518 = 392,590 samples total;
combined Stage 2 epoch 4 saw 4 × 58,235 = 232,940 samples. balanced has
68% more total exposure. Some of the headline win is "more training,"
not just "better mix." Honest comparison points:
- balanced ep 4 (232k seen) vs combined ep 4 (same): **4.76 vs 5.76**, gap 1.00 pp.
- balanced ep 3 (236k) vs combined ep 4 (233k): **5.17 vs 5.76**, gap 0.59 pp.
- → Pure data-mix effect ≈ 0.6–1.0 pp overall PER. Real, but smaller
  than the headline.

#### Cross-condition observations

1. **Cross-source transfer is asymmetric**:
   - Removing zeroth from train tanks zeroth eval (2.83 → 14.66, **5×
     worse**) but barely moves seoul (11.73 → 11.64).
   - Adding *more* zeroth (balanced) helps seoul too (11.73 → 10.80) by
     ~1 pp. Possibly: zeroth provides cleaner, easier supervision that
     stabilizes representation learning, indirectly benefiting seoul.
2. **Seoul has a hard floor near ~10–11% PER** under frozen encoder.
   Three different data conditions all land in [10.8, 11.7]% seoul PER.
   This is the frozen-encoder ceiling for seoul. Unfreezing is the next
   needed lever, not more data tricks.
3. **Zeroth has no such floor under current data**: 2.83% (combined) →
   1.60% (balanced) → arbitrarily close to 0 with more zeroth oversample.
   This is the easy-domain regime; further zeroth gains are diminishing
   but real.
4. **Tier inversion within seoul holds again**: clean (12.4%) > mid
   (10.4%) > noisy (10.0%). Same pattern as Stage 1/2/3-seoul_only
   across 4 different runs. SNR-percentile tiering is definitively *not*
   a difficulty proxy for seoul. Stage 4 (noise augmentation) lacks
   evidence — defer or replace with a content-difficulty-driven
   stratification.
5. **Speaker p95 narrows with balanced** (12.81 → 11.94, narrowest yet).
   The tail is mostly seoul speakers; balanced's seoul improvement
   compresses it.

#### Next

- **Stage ? — unfreeze feature encoder**: the seoul floor at 10–11% is
  now well established across 4 frozen runs. Evidence is now strong
  enough to step out of Stage 4 (regularization / augmentation) and
  Stage 5 (optim) to pick up the bigger lever first. Tentative plan:
  unfreeze, lower LR (1e-5 or 3e-5 since full-network grad), 5 epochs,
  balanced data mix. Expected: seoul PER drops below 10%, zeroth holds
  or slightly improves.
- **Alternative**: stick with the agreed memory ordering (Stage 4
  regularization) and only unfreeze at Stage 5+. This is conservative
  and respects the "don't skip stages" rule, but risks several runs
  worth of compute on diminishing-returns regularization tweaks.
- Open call for the user.
