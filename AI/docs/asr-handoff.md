# ASR Fine-tune Handoff (as of 2026-05-04)

For an agent picking up wav2vec2 Korean phoneme fine-tuning. This is the
**session-state delta**; persistent context lives in:

- [CLAUDE.md](../../CLAUDE.md) — repo overview, AI commands, Python 3.11
  pin, ASR dataset path-resolution rule
- [AI/docs/asr-dataset-handoff.md](asr-dataset-handoff.md) — dataset state, manifest layout, **§2 wav-path branching rule**
- [AI/docs/asr-smoke-notes.md](asr-smoke-notes.md) — Stage 0 results
- [AI/docs/asr-stage1.5-preprocessing.md](asr-stage1.5-preprocessing.md) — preprocessing decisions
- Auto-memory under `~/.claude/projects/-home-j-k14a302-S14P31A302/memory/`
  (loaded automatically each session) — W&B coords, GPU constraint, agreed
  experiment plan, source-mismatch finding

Read those first if anything below is unclear. **Don't re-derive what's in
those.**

---

## Where we are in the plan

Build order: **(c) smoke → (b) metrics → (a) Hydra configs**, with **Stage
1.5 (preprocessing diagnosis)** inserted between Stage 1 baseline and
Stage 2 fine-tune (see `asr_experiment_plan.md` memory).

| stage / step | status | artifact |
|---|---|---|
| (c) Stage 0 smoke pipeline | ✅ done | [smoke_train.py](../packages/asr/scripts/smoke_train.py), [asr-smoke-notes.md](asr-smoke-notes.md) |
| (b) Metrics module + unit tests | ✅ done | [bareun_asr/metrics.py](../packages/asr/src/bareun_asr/metrics.py), [test_metrics.py](../packages/asr/tests/test_metrics.py) |
| Stage 1.5 audio diagnosis | ✅ done | [diagnose_val_audio.py](../packages/asr/scripts/diagnose_val_audio.py), [asr-stage1.5-preprocessing.md](asr-stage1.5-preprocessing.md) |
| `bareun_common.audio` preprocessing module | ✅ done | [audio.py](../packages/common/src/bareun_common/audio.py) (peak / rms / none + `normalize()` for in-memory arrays) |
| (a) Hydra `configs/` skeleton | ✅ done | [configs/](../configs/) — module/dataset/model/trainer/preprocessing/experiment groups all populated |
| Stage 1 frozen baseline (1 epoch) | ✅ done | val 7.49 % overall PER |
| Stage 2 LR sweep (5 epoch, frozen) | ✅ done | winner LR=1e-4 (5.76 % val) |
| Stage 3 data ablation (seoul-only / combined / balanced) | ✅ done | **winner: balanced** (zeroth ×2 oversample) → 4.63 % val |
| Stage 4 SpecAugment (regularization) | ✅ done — negative result | +0.5 pp regression; defer |
| Stage 5 cosine LR scheduler | ✅ done — negative result | +0.6 pp regression; linear stays |
| Stage 7 phoneme n-gram LM rescoring | ✅ done | −0.35 pp test (beam+LM α=0.3); 4-gram stupid back-off, pure Python |
| Stage 8 held-out test eval | ✅ done | **test: 7.42 % (greedy) / 7.07 % (beam+LM)** trim-aware. Earlier 8.41 % was padded-frame artifact |
| Stage 6 backbone (xls-r-1b) | ❌ skipped | not pursued — Stage 3 floor + LM rescoring met the product bar; revisit only if seoul PER needs to break ~9 % |
| Stage 2-bis unfreeze conv | ❌ skipped | conv is ~7 M of 317 M params; not the bottleneck (transformer was trainable from Stage 1) |
| BE/ai-service integration | ⏳ next | `PhonemeRecognizer` packaged; Python 3.11 vs 3.12 decision still open — see [asr-serving-handoff.md](asr-serving-handoff.md) |
| `eval_split.py` trim patch | ⏳ next | currently doesn't trim padded frames; inflates PER by ~1 pp. Stage 7 decoder trims correctly |

---

## What this session did

**Code**:
- Added training deps to [packages/asr/pyproject.toml](../packages/asr/pyproject.toml): torch 2.5, torchaudio 2.5, transformers 4.57, datasets, accelerate, jiwer.
- [packages/asr/scripts/smoke_train.py](../packages/asr/scripts/smoke_train.py) — Stage 0 end-to-end pipeline (data loader with source-based wav prefix, processor wiring, LM head swap from 1205 → 39, fp16 train, eval). Imports from `bareun_asr.metrics`.
- [packages/asr/src/bareun_asr/metrics.py](../packages/asr/src/bareun_asr/metrics.py) — `ctc_greedy_decode`, `ids_to_phoneme_str`, `EvalRecord`, `per`, `per_by_group`, `speaker_per_distribution`, `per_phoneme_stats`, `confusion_matrix`, `summarize`.
- [packages/asr/tests/test_metrics.py](../packages/asr/tests/test_metrics.py) — 19 unit tests.
- [packages/asr/scripts/diagnose_val_audio.py](../packages/asr/scripts/diagnose_val_audio.py) — multiprocessing audio analysis (~30 s on 6,144 val utts with 16 workers).

**Docs**:
- Updated [CLAUDE.md](../../CLAUDE.md) — corrected `bareun-asr` description (wav2vec2 phoneme, not Whisper), added `ASR Dataset` section with the wav-path-branching gotcha.
- Wrote [asr-smoke-notes.md](asr-smoke-notes.md) and [asr-stage1.5-preprocessing.md](asr-stage1.5-preprocessing.md).

**Memory** (in `~/.claude/projects/.../memory/`):
- `wandb_coords.md` — entity `kangseunghun9927-sw-`, project `barnbarm`. Use env vars + `Trainer(report_to="wandb")`, **not** direct `wandb.init()`.
- `gpu_constraint.md` — V100-PCIE-32GB, **CUDA_VISIBLE_DEVICES=3 must be set before any torch import**, fp16 only (no bf16 on Volta).
- `asr_experiment_plan.md` — Stage ordering 0–8, hard rules (test split touched once, effective batch matched across hardware).
- `asr_audio_quality.md` — seoul vs zeroth disjoint quality regimes; **all stratified eval is mandatory**.

---

## What's next, in order

### 1. Build `bareun_common.audio` preprocessing module (blocks Stage 2)

File: `AI/packages/common/src/bareun_common/audio.py` (does not exist yet — `bareun_common` only has `schemas.py` today).

Functions needed:
```python
def peak_normalize(audio: np.ndarray, target_dbfs: float = -3.0) -> np.ndarray: ...
def rms_normalize(audio: np.ndarray, target_dbfs: float = -23.0) -> np.ndarray: ...
def load_and_normalize(path: Path, mode: Literal["peak","rms","none"], sample_rate: int = 16000) -> np.ndarray: ...
```

Must be **stateless** (functional) and **deterministic** so the same wav
always normalizes the same way. Apply to both train and eval — never
train-only. Justification: 24 dB volume span in val (see
asr-stage1.5-preprocessing.md).

Add unit tests at `packages/common/tests/test_audio.py`. Then update
`smoke_train.py` and `diagnose_val_audio.py` to use it (so the module is
exercised by real workloads).

### 2. Wire tier metadata into eval records (blocks Stage 2)

`AI/outputs/asr_diagnosis/val_stats.jsonl` already has per-utt
`{id, source, tier}`. The eval-side data loader (currently in
smoke_train.py) needs to:
- Load that jsonl as a side-table indexed by `id`
- Attach `tier` to each `EvalRecord`
- Add `tier` field to `EvalRecord` dataclass
- Add `per_by_group(records, id2tok, "tier")` to `summarize()` output

After this, every eval prints `per_seoul_clean / per_seoul_mid /
per_seoul_noisy / per_zeroth_korean_clean` (and any other source × tier
combination that exists). **Without this, Stage 2 results are uninformative.**

### 3. Build (a) Hydra `configs/` skeleton

[configs/config.yaml](../configs/config.yaml) already has the root
defaults. Missing concrete groups for ASR:
- `configs/module/asr.yaml` — top-level module config, points to
  data/model/trainer
- `configs/model/wav2vec2_xlsr.yaml` — base = `kresnik/wav2vec2-large-xlsr-korean`,
  freeze_feature_encoder=true initially
- `configs/dataset/combined.yaml` — manifest paths, source filter,
  tier filter, max duration
- `configs/trainer/v100_single.yaml` — fp16 (NOT bf16), per_device_batch=8
  initially, grad_accum tunable
- `configs/preprocessing/peak.yaml`, `rms.yaml`, `none.yaml` — ablation
  selectors

Then implement `bareun_asr.train_entrypoint(cfg: DictConfig) -> None` in
`packages/asr/src/bareun_asr/train.py` and wire `scripts/train.py` to
dispatch to it (`scripts/train.py` currently raises NotImplementedError).
Reuse the dataset/model/trainer scaffolding from `smoke_train.py` — the
smoke is the prototype.

Don't go to W&B yet at this stage; print metrics locally first to verify
the Hydra config wiring before adding logging.

### 4. Stage 1: zero-shot baseline (smoke→real eval)

Run inference (no training) on the **full val** with kresnik's pretrained
weights. Note: kresnik's original head emits 1205 Korean characters, not
phonemes — so a true zero-shot phoneme baseline doesn't exist. Best
proxy is **1 epoch of frozen-encoder training** with our 39-phoneme head,
then eval. Establishes "starting PER" against which all later sweeps
compare.

Store result in a new `AI/docs/asr-results.md` — committed. Will be
appended each stage.

### 5. Stage 2: minimal fine-tune (LR sweep)

LR ∈ {3e-5, 1e-4, 3e-4} × 5 epochs, frozen feature encoder, full train
set. Pick best by val PER (overall **and** stratified). This becomes the
baseline config that later stages build on.

W&B logging on from here. Set:
```bash
export WANDB_ENTITY=kangseunghun9927-sw-
export WANDB_PROJECT=barnbarm
```
and `Trainer(report_to="wandb")` in `TrainingArguments`.

---

## Critical gotchas (will bite a fresh agent)

1. **Wav path branching by `source` field**. Seoul resolves under
   `AI/data/dataset_build/artifacts/seoul_processed/`, Zeroth under
   `AI/data/`. Skipping the branch silently drops one corpus. Helper in
   `smoke_train.py:resolve_wav`. Also documented in
   asr-dataset-handoff.md §2 and CLAUDE.md.

2. **Wav2Vec2CTCTokenizer is a character splitter**. Its `tokenize()`
   would split phoneme `c0` into `["c","0"]`. We bypass this by
   building label IDs manually from `vocab.json` (`[vocab[p] for p in
   phonemes.split()]`). The tokenizer is still loaded for `pad_token_id`
   and to hold the vocab — but never feed text through it.

3. **Trainer cross-batch pads predictions with -100**. `compute_metrics`
   must remap before lookup. `ctc_greedy_decode` already handles
   negative IDs as blank — just feed predictions to it directly.

4. **CUDA_VISIBLE_DEVICES=3 must be set before any torch import**.
   `os.environ.setdefault("CUDA_VISIBLE_DEVICES", "3")` at the top of
   every entry-point script. V100 is index 3 on this host; other
   indices are not available. Single GPU only — no DDP/FSDP.

5. **V100 is Volta (capability 7.0): fp16 yes, bf16 NO**. Use
   `fp16=True` in `TrainingArguments`, not `bf16=True`. bf16 silently
   downcasts to fp32 on Volta and tanks throughput.

6. **20-step training producing empty hypotheses is normal** for fresh
   CTC heads (blank-collapse phase). Only judge model quality after
   ≥ 1k steps of fine-tuning. Don't refactor the loss function in panic.

7. **`Trainer` evaluation uses `SequentialSampler`**, so `compute_metrics`
   can index `val_recs` in order to attach metadata. If you ever set
   a custom eval_sampler, this assumption breaks.

8. **pytest must be invoked from `AI/`** (or a subdir below it) — running
   from `S14P31A302/` resolves wrong paths and discovers zero tests. Use
   `cd AI && uv run pytest packages/asr/tests/`.

---

## Open decisions (need user input before proceeding)

- **W&B project naming.** The W&B project is `barnbarm` per user
  confirmation, but `configs/config.yaml` still has `project: bareun-ai`
  as placeholder. Either change config, create `bareun-ai` in W&B, or
  rename the project. **Has not been decided yet.**

- **W&B `entity` field in config.** Memory has it; config.yaml has
  `entity: null`. Update when W&B is wired in (Stage 2 — not Stage 0/1).

- **In-memory vs streaming dataset for Stage 2+.** Smoke loads everything
  into memory (fine for 100 utts; not for 58k train ≈ 50–80 GB raw
  float32). Plan in smoke notes is to switch to HF `datasets`
  `cast_column("audio", Audio(sampling_rate=16000))` with lazy decode.
  Implement when wiring the real data loader.

---

## Quick verification commands

```bash
cd /home/j-k14a302/S14P31A302/AI

# unit tests pass
uv run pytest packages/asr/tests/      # → 19 passed

# smoke pipeline runs end-to-end (~30 s)
uv run python packages/asr/scripts/smoke_train.py

# regenerate val audio diagnosis (~30 s with 16 workers)
uv run python packages/asr/scripts/diagnose_val_audio.py
```

Expected smoke outcome: pre-train PER ≈ 1.9, 20-step post PER = 1.0
(blank-collapse), loss 16 → ~3.5. Anything materially different
indicates an environmental change worth investigating before proceeding.
