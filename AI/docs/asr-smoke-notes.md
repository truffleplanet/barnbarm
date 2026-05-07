# Stage 0 — Smoke Test Notes (2026-05-04)

End-to-end pipeline check for wav2vec2 Korean phoneme fine-tuning. **Not a real training run.** Goal was to surface integration risks before investing in Hydra/W&B wiring.

## Run

```bash
cd AI
uv run python packages/asr/scripts/smoke_train.py
```

- Subset: 100 train / 50 val utterances (max 12s)
- Steps: 20 (bs=4, lr=3e-4, fp16)
- GPU: V100-PCIE-32GB (CUDA_VISIBLE_DEVICES=3)
- Base: `kresnik/wav2vec2-large-xlsr-korean`, LM head re-initialized to vocab=39

## Results

| Stage | eval_loss | PER | Note |
|---|---:|---:|---|
| Pre-train (random head) | 15.98 | 1.88 | predictions long & noisy, huge insertion count |
| After 20 steps | 4.01 | 1.00 | predictions empty — **expected blank-collapse phase** |

Throughput: ~5.9 train steps/s, ~14 eval steps/s on short utterances.

## What this proved

- ✅ `source`-based wav path resolution (Seoul prefix vs Zeroth) works on real data
- ✅ Manual phoneme→ID tokenization (bypassing Wav2Vec2CTCTokenizer's character splitter) — required because phonemes are 2-char tokens like `c0`, `ee`
- ✅ `Wav2Vec2ForCTC.from_pretrained(..., vocab_size=39, ignore_mismatched_sizes=True)` correctly swaps the LM head (1205 → 39) and warns
- ✅ V100 FP16 (no bf16 path) — no NaN, grad_norm in healthy range (12–32 early)
- ✅ HF `Trainer` integration: `preprocess_logits_for_metrics` (argmax early) + `compute_metrics` (CTC greedy collapse + jiwer PER)
- ✅ Dataset / collator wiring: per-example normalize via `processor()` upfront, batch padding via `processor.feature_extractor.pad` + `processor.tokenizer.pad`

## Sharp edges discovered

1. **Trainer pads predictions across batches with `-100`** — `compute_metrics` must `np.where(pred == -100, blank_id, pred)` before lookup, not just for labels. (Caught and fixed during smoke.)
2. **Wav2Vec2CTCTokenizer assumes character vocab**; we feed multi-char phoneme tokens. So we hand-build label IDs from `vocab.json` rather than using `tokenizer(text)`. The tokenizer is still used for `pad_token_id` and as a holder for the vocab — but its `tokenize()` would split `c0` → `["c","0"]`, which would silently corrupt training.
3. **20 steps of CTC fine-tuning collapses to all-blank** when the LM head is freshly re-initialized — not a bug, well-known wav2vec2 behavior. Real Stage 2 needs longer warmup + at least 1k steps before judging anything.
4. **Some Zeroth records have no `duration` field** — the loader treats missing duration as "keep". Will need explicit `soundfile.info()` length filtering at scale, OR `process_zeroth.py` patch (see handoff §1).

## Open questions for next stages

- **Stage 1 (zero-shot baseline)**: kresnik's original head outputs 1205 Korean character IDs, not phonemes — so a true zero-shot inference baseline doesn't exist for our task. We can still establish a baseline from a **lightly fine-tuned** model (e.g., 1 epoch with frozen feature encoder) before sweeping LR.
- **Stage 1.5 (preprocessing diagnosis)**: need val-side audio analysis script — RMS distribution, silero-VAD-based SNR estimate, tier-cut into clean/mid/noisy, then per-tier baseline PER. Not built yet.
- **Effective batch sizing on V100**: short-utt smoke ran fine at bs=4. With max-15s utts, single V100 32GB can probably do bs=8–12 fp16 fine-tune of `wav2vec2-large` (~315M); xls-r-1b will need grad accumulation. Confirm during Stage 2.
- **Loader I/O**: smoke loaded everything into memory. For 58k train recs that's not viable (probably ~50–80GB raw float32). Switch to streaming `Dataset.from_generator` or HF `audiofolder` with `cast_column("audio", Audio(sampling_rate=16000))` + lazy decode in Stage 2.

## Files

- Script: [packages/asr/scripts/smoke_train.py](../packages/asr/scripts/smoke_train.py)
- Output dir: `outputs/asr_smoke/` (gitignored via `outputs/`)
