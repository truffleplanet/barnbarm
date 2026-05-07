"""Stage 0 smoke test for wav2vec2 Korean phoneme fine-tuning.

Goal: verify the pipeline survives end-to-end on a tiny subset —
data loading with source-based wav prefix, processor wiring,
model head swap, CTC training step, and PER eval. NOT a real run.

Run from AI/:
    uv run python packages/asr/scripts/smoke_train.py
"""

from __future__ import annotations

import os

# V100 pin must happen before any cuda-touching import.
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "3")

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import torch
from datasets import Dataset
from transformers import (
    Trainer,
    TrainingArguments,
    Wav2Vec2CTCTokenizer,
    Wav2Vec2FeatureExtractor,
    Wav2Vec2ForCTC,
    Wav2Vec2Processor,
)

from bareun_asr.metrics import (
    EvalRecord,
    ctc_greedy_decode,
    ids_to_phoneme_str,
    summarize,
)
from bareun_common.audio import NormalizeMode, load_and_normalize

AI_ROOT = Path(__file__).resolve().parents[3]
DATA_ROOT = AI_ROOT / "data"
ARTIFACTS = DATA_ROOT / "dataset_build/artifacts/combined"
SEOUL_PREFIX = DATA_ROOT / "dataset_build/artifacts/seoul_processed"
VOCAB_PATH = ARTIFACTS / "vocab.json"
# Stage 1.5 audio diagnosis output — joined into eval records for tier strata.
VAL_STATS_PATH = AI_ROOT / "outputs/asr_diagnosis/val_stats.jsonl"

BASE_MODEL = "kresnik/wav2vec2-large-xlsr-korean"
N_TRAIN = 100
N_VAL = 50
MAX_DUR_SEC = 12.0
SAMPLE_RATE = 16_000
# Smoke exercises peak normalization so the bareun_common.audio path
# runs end-to-end. Real ablation lives in Stage 2 Hydra configs.
NORMALIZE_MODE: NormalizeMode = "peak"


def resolve_wav(rec: dict[str, Any]) -> Path:
    if rec["source"] == "seoul":
        return SEOUL_PREFIX / rec["wav"]
    return DATA_ROOT / rec["wav"]


def load_tier_table(path: Path) -> dict[str, str]:
    """Load id → tier from Stage 1.5 diagnosis. Returns {} if absent."""
    if not path.exists():
        print(f"  warning: {path} not found; tier strata will be 'unknown'")
        return {}
    table: dict[str, str] = {}
    with path.open() as f:
        for line in f:
            r = json.loads(line)
            if "tier" in r:
                table[r["id"]] = r["tier"]
    return table


def load_subset(split: str, n: int) -> list[dict[str, Any]]:
    """Take the first `n` records that fit MAX_DUR_SEC (or have no duration field)."""
    out: list[dict[str, Any]] = []
    with (ARTIFACTS / f"manifest_{split}.jsonl").open() as f:
        for line in f:
            r = json.loads(line)
            dur = r.get("duration")
            if dur is None or dur <= MAX_DUR_SEC:
                out.append(r)
            if len(out) >= n:
                break
    return out


def build_dataset(
    records: list[dict[str, Any]],
    vocab: dict[str, int],
    processor: Wav2Vec2Processor,
) -> Dataset:
    rows: dict[str, list[Any]] = {"input_values": [], "labels": [], "id": []}
    for r in records:
        wav_path = resolve_wav(r)
        audio = load_and_normalize(wav_path, mode=NORMALIZE_MODE, sample_rate=SAMPLE_RATE)
        # Feature extractor handles per-utterance normalize wav2vec2 expects.
        proc = processor(audio, sampling_rate=SAMPLE_RATE)
        rows["input_values"].append(proc.input_values[0])
        rows["labels"].append([vocab[p] for p in r["phonemes"].split()])
        rows["id"].append(r["id"])
    return Dataset.from_dict(rows)


@dataclass
class CTCDataCollator:
    processor: Wav2Vec2Processor
    pad_label_id: int = -100

    def __call__(self, features: list[dict[str, Any]]) -> dict[str, torch.Tensor]:
        input_features = [{"input_values": f["input_values"]} for f in features]
        label_features = [{"input_ids": f["labels"]} for f in features]
        batch = self.processor.feature_extractor.pad(
            input_features, padding=True, return_tensors="pt"
        )
        labels_batch = self.processor.tokenizer.pad(
            label_features, padding=True, return_tensors="pt"
        )
        labels = labels_batch["input_ids"].masked_fill(
            labels_batch.attention_mask.ne(1), self.pad_label_id
        )
        batch["labels"] = labels
        return batch


def main() -> None:
    print(f"CUDA_VISIBLE_DEVICES={os.environ.get('CUDA_VISIBLE_DEVICES')}")
    print(
        f"torch {torch.__version__}  cuda_available={torch.cuda.is_available()}  "
        f"device_count={torch.cuda.device_count()}"
    )
    if torch.cuda.is_available():
        print(f"device 0: {torch.cuda.get_device_name(0)}")

    with VOCAB_PATH.open() as f:
        vocab: dict[str, int] = json.load(f)
    blank_id = vocab["<pad>"]
    id2tok = {i: t for t, i in vocab.items()}
    print(f"vocab: {len(vocab)} entries, blank_id={blank_id}")

    print(f"loading manifests (N_TRAIN={N_TRAIN}, N_VAL={N_VAL}, max_dur={MAX_DUR_SEC}s)")
    train_recs = load_subset("train", N_TRAIN)
    val_recs = load_subset("val", N_VAL)
    print(f"  train={len(train_recs)} val={len(val_recs)}")

    val_tiers = load_tier_table(VAL_STATS_PATH)
    print(f"  val tier table: {len(val_tiers)} entries")

    print(f"loading processor + base model: {BASE_MODEL}")
    tokenizer = Wav2Vec2CTCTokenizer(
        str(VOCAB_PATH),
        unk_token="<unk>",
        pad_token="<pad>",
        word_delimiter_token="|",
    )
    feature_extractor = Wav2Vec2FeatureExtractor.from_pretrained(BASE_MODEL)
    processor = Wav2Vec2Processor(feature_extractor=feature_extractor, tokenizer=tokenizer)

    print("loading audio + building datasets in-memory")
    train_ds = build_dataset(train_recs, vocab, processor)
    val_ds = build_dataset(val_recs, vocab, processor)

    print("instantiating Wav2Vec2ForCTC with new CTC head (vocab=39)")
    model = Wav2Vec2ForCTC.from_pretrained(
        BASE_MODEL,
        vocab_size=len(vocab),
        ctc_loss_reduction="mean",
        pad_token_id=tokenizer.pad_token_id,
        ignore_mismatched_sizes=True,
    )
    model.freeze_feature_encoder()

    def preprocess_logits_for_metrics(logits, labels):
        if isinstance(logits, tuple):
            logits = logits[0]
        return logits.argmax(dim=-1)

    def compute_metrics(eval_pred) -> dict[str, Any]:
        # Trainer eval uses SequentialSampler, so prediction order matches val_recs.
        pred_seqs = ctc_greedy_decode(eval_pred.predictions, blank_id=blank_id)
        label_ids = np.where(
            eval_pred.label_ids == -100, tokenizer.pad_token_id, eval_pred.label_ids
        )
        ref_seqs = [list(seq) for seq in label_ids]

        records = [
            EvalRecord(
                id=r["id"],
                ref_ids=tuple(ref),
                hyp_ids=tuple(hyp),
                source=r["source"],
                speaker=r["speaker"],
                tier=val_tiers.get(r["id"], "unknown"),
            )
            for r, ref, hyp in zip(val_recs, ref_seqs, pred_seqs, strict=True)
        ]
        stats = summarize(records, id2tok)

        print("\n--- sample predictions ---")
        for i in range(min(3, len(pred_seqs))):
            print(f"  REF: {ids_to_phoneme_str(ref_seqs[i], id2tok)}")
            print(f"  HYP: {ids_to_phoneme_str(pred_seqs[i], id2tok)}\n")

        # Flatten nested fields to scalar log entries Trainer will accept.
        flat: dict[str, Any] = {"per": stats["per"]}
        for src, val in stats.get("per_by_source", {}).items():
            flat[f"per_{src}"] = val
        for tier, val in stats.get("per_by_tier", {}).items():
            flat[f"per_tier_{tier}"] = val
        for label, val in stats.get("per_by_source_tier", {}).items():
            # 'seoul:clean' → 'per_seoul_clean'
            flat[f"per_{label.replace(':', '_')}"] = val
        for k in ("speaker_per_mean", "speaker_per_p50", "speaker_per_p95"):
            if k in stats:
                flat[k] = stats[k]
        return flat

    out_dir = AI_ROOT / "outputs/asr_smoke"
    out_dir.mkdir(parents=True, exist_ok=True)

    args = TrainingArguments(
        output_dir=str(out_dir),
        per_device_train_batch_size=4,
        per_device_eval_batch_size=4,
        gradient_accumulation_steps=1,
        max_steps=20,
        learning_rate=3e-4,
        warmup_steps=5,
        fp16=True,  # V100 (Volta): fp16 only — no bf16
        logging_steps=5,
        eval_strategy="steps",
        eval_steps=20,
        save_strategy="no",
        report_to="none",
        dataloader_num_workers=0,
        remove_unused_columns=False,
        seed=42,
    )

    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        data_collator=CTCDataCollator(processor=processor),
        compute_metrics=compute_metrics,
        preprocess_logits_for_metrics=preprocess_logits_for_metrics,
        processing_class=processor.feature_extractor,
    )

    print("\n=== zero-shot eval (pre-train) ===")
    pre_metrics = trainer.evaluate()
    print(pre_metrics)

    print("\n=== train 20 steps ===")
    trainer.train()

    print("\n=== post-train eval ===")
    post_metrics = trainer.evaluate()
    print(post_metrics)

    print("\nsmoke done.")


if __name__ == "__main__":
    main()
