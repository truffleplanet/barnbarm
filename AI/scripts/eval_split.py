"""Stage 8 — held-out evaluation of a trained checkpoint on any manifest split.

Runs batched ASR inference + stratified PER over a manifest's records
without touching the training stack (Hydra / Trainer) — just transformers
+ our own decoding/metrics modules. Used for:
- Stage 8: locking in the final TEST PER for the chosen model (manifest is
  touched exactly once, per memory rule)
- Re-validating a checkpoint on val without rerunning training
- Comparing checkpoints on a fixed split

Usage::

    cd AI
    uv run python scripts/eval_split.py \\
        --checkpoint outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075 \\
        --manifest data/dataset_build/artifacts/combined/manifest_test.jsonl \\
        --device cuda:3 --batch-size 16

GPU 3 is the training-pinned index; reuse it here only when training
is idle. CPU works (slow): omit ``--device``.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

# Default to V100 idx 3 (the only assigned card on this host). Override
# via --device if a different card is free.
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "3")

import numpy as np
import torch
from torch.utils.data import DataLoader, Dataset
from transformers import (
    Wav2Vec2CTCTokenizer,
    Wav2Vec2FeatureExtractor,
    Wav2Vec2ForCTC,
    Wav2Vec2Processor,
)

from bareun_asr.decoding import ctc_greedy_decode
from bareun_asr.metrics import EvalRecord, summarize
from bareun_common.audio import TARGET_SR, load_and_normalize


def _resolve_wav(rec: dict, data_root: Path, seoul_prefix: Path) -> Path:
    if rec["source"] == "seoul":
        return seoul_prefix / rec["wav"]
    return data_root / rec["wav"]


class ManifestWavDataset(Dataset):
    """Lazily decode + normalize wavs from a manifest record list."""

    def __init__(
        self,
        records: list[dict],
        vocab: dict[str, int],
        *,
        normalize_mode: str,
        sample_rate: int,
        data_root: Path,
        seoul_prefix: Path,
    ) -> None:
        self.records = records
        self.vocab = vocab
        self.normalize_mode = normalize_mode
        self.sample_rate = sample_rate
        self.data_root = data_root
        self.seoul_prefix = seoul_prefix

    def __len__(self) -> int:
        return len(self.records)

    def __getitem__(self, idx: int) -> dict:
        r = self.records[idx]
        wav = _resolve_wav(r, self.data_root, self.seoul_prefix)
        audio = load_and_normalize(
            wav, mode=self.normalize_mode, sample_rate=self.sample_rate
        )
        labels = [self.vocab[p] for p in r["phonemes"].split()]
        return {"audio": audio, "labels": labels, "idx": idx}


def _collate(features: list[dict], processor: Wav2Vec2Processor, sample_rate: int):
    audios = [f["audio"] for f in features]
    batch = processor(
        audios, sampling_rate=sample_rate, padding=True, return_tensors="pt"
    )
    label_features = [{"input_ids": f["labels"]} for f in features]
    labels_batch = processor.tokenizer.pad(
        label_features, padding=True, return_tensors="pt"
    )
    labels = labels_batch["input_ids"].masked_fill(
        labels_batch.attention_mask.ne(1), -100
    )
    indices = torch.tensor([f["idx"] for f in features], dtype=torch.long)
    return batch.input_values, batch.attention_mask, labels, indices


def _load_tier_table(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    table: dict[str, str] = {}
    with path.open() as f:
        for line in f:
            r = json.loads(line)
            if "tier" in r:
                table[r["id"]] = r["tier"]
    return table


def main() -> int:
    p = argparse.ArgumentParser(prog="eval_split")
    p.add_argument("--checkpoint", required=True, type=Path)
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument(
        "--vocab",
        type=Path,
        default=Path("data/dataset_build/artifacts/combined/vocab.json"),
    )
    p.add_argument("--data-root", type=Path, default=Path("data"))
    p.add_argument(
        "--seoul-prefix",
        type=Path,
        default=Path("data/dataset_build/artifacts/seoul_processed"),
    )
    p.add_argument(
        "--tier-table",
        type=Path,
        default=Path("outputs/asr_diagnosis/val_stats.jsonl"),
        help="Optional id→tier join (val-only by design). Missing file is fine.",
    )
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--normalize", default="peak", choices=["peak", "rms", "none"])
    p.add_argument("--max-duration", type=float, default=12.0)
    p.add_argument("--num-workers", type=int, default=4)
    p.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Where to dump JSON. Default: <checkpoint>/eval_<manifest_stem>.json",
    )
    args = p.parse_args()

    # Vocab
    with args.vocab.open() as f:
        vocab: dict[str, int] = json.load(f)
    blank_id = vocab["<pad>"]
    id2tok = {i: t for t, i in vocab.items()}

    # Manifest (with same max-duration filter used for train/val)
    records: list[dict] = []
    with args.manifest.open() as f:
        for line in f:
            r = json.loads(line)
            dur = r.get("duration")
            if (
                args.max_duration is not None
                and dur is not None
                and dur > args.max_duration
            ):
                continue
            records.append(r)
    print(f"loaded {len(records)} utts from {args.manifest}")

    # Optional tier join
    tier_table = _load_tier_table(args.tier_table)
    if tier_table:
        print(f"tier table: {len(tier_table)} entries from {args.tier_table}")

    # Model + processor
    feature_extractor = Wav2Vec2FeatureExtractor.from_pretrained(str(args.checkpoint))
    tokenizer = Wav2Vec2CTCTokenizer(
        str(args.vocab),
        unk_token="<unk>",
        pad_token="<pad>",
        word_delimiter_token="|",
    )
    processor = Wav2Vec2Processor(
        feature_extractor=feature_extractor, tokenizer=tokenizer
    )
    model = Wav2Vec2ForCTC.from_pretrained(str(args.checkpoint))
    model.to(args.device).eval()

    if args.device.startswith("cuda"):
        model = model.half()  # fp16 for speed; matches training precision

    # DataLoader
    ds = ManifestWavDataset(
        records,
        vocab,
        normalize_mode=args.normalize,
        sample_rate=TARGET_SR,
        data_root=args.data_root,
        seoul_prefix=args.seoul_prefix,
    )
    loader = DataLoader(
        ds,
        batch_size=args.batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        collate_fn=lambda b: _collate(b, processor, TARGET_SR),
    )

    # Inference loop. SequentialSampler + shuffle=False preserves manifest
    # order so we can map each prediction back via the indices the dataset
    # emits in __getitem__.
    eval_records: list[EvalRecord] = []
    t0 = time.time()
    with torch.no_grad():
        for input_values, attention_mask, labels, indices in loader:
            input_values = input_values.to(args.device)
            if args.device.startswith("cuda"):
                input_values = input_values.half()
            attention_mask = attention_mask.to(args.device)
            logits = model(input_values, attention_mask=attention_mask).logits
            pred_ids = logits.argmax(dim=-1).cpu().numpy()
            decoded = ctc_greedy_decode(pred_ids, blank_id=blank_id)
            label_ids = labels.numpy()
            for batch_pos, idx in enumerate(indices.tolist()):
                r = records[idx]
                ref = [int(x) for x in label_ids[batch_pos] if int(x) != -100]
                eval_records.append(
                    EvalRecord(
                        id=r["id"],
                        ref_ids=tuple(ref),
                        hyp_ids=tuple(decoded[batch_pos]),
                        source=r["source"],
                        speaker=r.get("speaker", "unknown"),
                        tier=tier_table.get(r["id"], "unknown"),
                    )
                )
    elapsed = time.time() - t0
    print(
        f"inference: {len(eval_records)} utts in {elapsed:.1f}s "
        f"({len(eval_records) / elapsed:.1f} utt/s)"
    )

    # Stratified summary
    stats = summarize(eval_records, id2tok)

    # Pretty-print
    print(f"\nOVERALL PER: {stats['per']:.4f}")
    print("by source:")
    for k, v in sorted((stats.get("per_by_source") or {}).items()):
        print(f"  {k}: {v:.4f}")
    if any(t != "unknown" for t in (stats.get("per_by_tier") or {})):
        print("by source × tier:")
        for k, v in sorted((stats.get("per_by_source_tier") or {}).items()):
            print(f"  {k.replace(':', '_')}: {v:.4f}")
    print("speaker:")
    for k in ("speaker_per_mean", "speaker_per_p50", "speaker_per_p95"):
        if k in stats:
            print(f"  {k}: {stats[k]:.4f}")

    # Persist
    out = args.out or (
        args.checkpoint.parent.parent / f"eval_{args.manifest.stem}.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)

    def _stripped(d: dict | None) -> dict | None:
        # Drop the 'unknown' tier entry to keep the JSON readable when no
        # tier table joined (test split has none).
        if not d:
            return d
        return {k: v for k, v in d.items() if "unknown" not in k}

    payload = {
        "checkpoint": str(args.checkpoint),
        "manifest": str(args.manifest),
        "n_utts": len(eval_records),
        "elapsed_sec": elapsed,
        "per": stats["per"],
        "per_by_source": _stripped(stats.get("per_by_source")),
        "per_by_tier": _stripped(stats.get("per_by_tier")),
        "per_by_source_tier": _stripped(stats.get("per_by_source_tier")),
        "speaker_per_mean": stats.get("speaker_per_mean"),
        "speaker_per_p50": stats.get("speaker_per_p50"),
        "speaker_per_p95": stats.get("speaker_per_p95"),
    }
    out.write_text(json.dumps(payload, indent=2))
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
