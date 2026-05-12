"""Stage 7 — CTC beam search + phoneme n-gram LM rescoring.

End-to-end driver:
1. Build a 4-gram phoneme LM from the combined train manifest.
2. Cache (T, V) logits for a configurable manifest split (val by default)
   from a chosen checkpoint — single forward-pass cost amortizes
   across alpha/beta/beam_width sweeps.
3. Decode each utt three ways — greedy, beam (no LM), beam + LM — and
   report stratified PER.

Usage::

    cd AI
    uv run python scripts/run_stage7_beam_lm.py \\
        --checkpoint outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075 \\
        --manifest data/dataset_build/artifacts/combined/manifest_val.jsonl \\
        --limit 200 \\
        --alpha 0.5 --beta 0.0 --beam-width 32
"""

from __future__ import annotations

import argparse
import json
import os
import pickle
import time
from collections import defaultdict
from pathlib import Path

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

from bareun_asr.beam_decoding import beam_decode
from bareun_asr.decoding import ctc_greedy_decode
from bareun_asr.lm import PhonemeNgramLM
from bareun_asr.metrics import EvalRecord, summarize
from bareun_common.audio import TARGET_SR, load_and_normalize


# ----------------------------------------------------------------------
# Helpers (copied from eval_split to keep this script self-contained)
# ----------------------------------------------------------------------


def _resolve_wav(rec, data_root, seoul_prefix):
    if rec["source"] == "seoul":
        return seoul_prefix / rec["wav"]
    return data_root / rec["wav"]


class WavDataset(Dataset):
    def __init__(self, records, vocab, *, data_root, seoul_prefix):
        self.records = records
        self.vocab = vocab
        self.data_root = data_root
        self.seoul_prefix = seoul_prefix

    def __len__(self):
        return len(self.records)

    def __getitem__(self, idx):
        r = self.records[idx]
        wav = _resolve_wav(r, self.data_root, self.seoul_prefix)
        audio = load_and_normalize(wav, mode="peak", sample_rate=TARGET_SR)
        labels = [self.vocab[p] for p in r["phonemes"].split()]
        return {"audio": audio, "labels": labels, "idx": idx}


def _collate(features, processor):
    audios = [f["audio"] for f in features]
    batch = processor(
        audios, sampling_rate=TARGET_SR, padding=True, return_tensors="pt"
    )
    label_features = [{"input_ids": f["labels"]} for f in features]
    labels_batch = processor.tokenizer.pad(
        label_features, padding=True, return_tensors="pt"
    )
    labels = labels_batch["input_ids"].masked_fill(
        labels_batch.attention_mask.ne(1), -100
    )
    indices = torch.tensor([f["idx"] for f in features], dtype=torch.long)
    audio_lengths = torch.tensor(
        [len(f["audio"]) for f in features], dtype=torch.long
    )
    return batch.input_values, batch.attention_mask, labels, indices, audio_lengths


# ----------------------------------------------------------------------
# LM build
# ----------------------------------------------------------------------


def build_lm(train_manifest: Path, order: int) -> PhonemeNgramLM:
    print(f"reading phonemes from {train_manifest}")
    seqs: list[list[str]] = []
    with train_manifest.open() as f:
        for line in f:
            r = json.loads(line)
            seqs.append(r["phonemes"].split())
    print(f"  {len(seqs)} utts, {sum(len(s) for s in seqs)} tokens total")
    print(f"training {order}-gram LM (stupid back-off)…")
    t0 = time.time()
    lm = PhonemeNgramLM.from_sequences(seqs, order=order)
    print(f"  built in {time.time() - t0:.1f}s; stats={lm.stats()}")
    return lm


# ----------------------------------------------------------------------
# Forward + cache logits
# ----------------------------------------------------------------------


def cache_logits(
    records: list[dict],
    *,
    checkpoint: Path,
    vocab_path: Path,
    device: str,
    batch_size: int,
    data_root: Path,
    seoul_prefix: Path,
    out_path: Path,
) -> tuple[list[np.ndarray], list[list[int]]]:
    """Run model forward once, save (T, V) logits + reference label ids per utt."""
    if out_path.exists():
        print(f"loading cached logits from {out_path}")
        with out_path.open("rb") as f:
            payload = pickle.load(f)
        return payload["logits"], payload["labels"]

    print(f"forward pass on {len(records)} utts (device={device}, bs={batch_size})")
    with vocab_path.open() as f:
        vocab = json.load(f)

    feature_extractor = Wav2Vec2FeatureExtractor.from_pretrained(str(checkpoint))
    tokenizer = Wav2Vec2CTCTokenizer(
        str(vocab_path),
        unk_token="<unk>",
        pad_token="<pad>",
        word_delimiter_token="|",
    )
    processor = Wav2Vec2Processor(
        feature_extractor=feature_extractor, tokenizer=tokenizer
    )
    model = Wav2Vec2ForCTC.from_pretrained(str(checkpoint))
    model.to(device).eval()
    if device.startswith("cuda"):
        model = model.half()

    ds = WavDataset(records, vocab, data_root=data_root, seoul_prefix=seoul_prefix)
    loader = DataLoader(
        ds,
        batch_size=batch_size,
        shuffle=False,
        num_workers=4,
        collate_fn=lambda b: _collate(b, processor),
    )

    # Frame stride for wav2vec2-large: 320 samples per output frame at 16 kHz.
    frame_stride = 320

    all_logits: list[np.ndarray | None] = [None] * len(records)
    all_labels: list[list[int] | None] = [None] * len(records)

    t0 = time.time()
    with torch.no_grad():
        for input_values, attention_mask, labels, indices, audio_lengths in loader:
            input_values = input_values.to(device)
            if device.startswith("cuda"):
                input_values = input_values.half()
            attention_mask = attention_mask.to(device)
            out = model(input_values, attention_mask=attention_mask).logits
            logits_np = out.float().cpu().numpy()
            label_np = labels.numpy()
            for k, idx in enumerate(indices.tolist()):
                # Trim padded frames using the actual audio length.
                n_frames = int(audio_lengths[k].item()) // frame_stride
                # Clamp to actual logit length in case the integer division
                # over- or under-shoots by 1 — model rounds via conv stride.
                n_frames = max(1, min(n_frames, logits_np.shape[1]))
                all_logits[idx] = logits_np[k, :n_frames].copy()
                ref = [int(x) for x in label_np[k] if int(x) != -100]
                all_labels[idx] = ref
    elapsed = time.time() - t0
    print(
        f"  forward done in {elapsed:.1f}s "
        f"({len(records) / elapsed:.1f} utt/s); saving to {out_path}"
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("wb") as f:
        pickle.dump({"logits": all_logits, "labels": all_labels}, f)
    return all_logits, all_labels  # type: ignore[return-value]


# ----------------------------------------------------------------------
# Decode + report
# ----------------------------------------------------------------------


def decode_and_score(
    records: list[dict],
    logits_list: list[np.ndarray],
    labels_list: list[list[int]],
    vocab: dict[str, int],
    id2tok: dict[int, str],
    *,
    label: str,
    decoder_fn,
) -> dict:
    """Run a decoder on every utt, collect PER stats."""
    t0 = time.time()
    eval_records: list[EvalRecord] = []
    for rec, logits, label_ids in zip(records, logits_list, labels_list, strict=True):
        hyp = decoder_fn(logits)
        eval_records.append(
            EvalRecord(
                id=rec["id"],
                ref_ids=tuple(label_ids),
                hyp_ids=tuple(hyp),
                source=rec["source"],
                speaker=rec.get("speaker", "unknown"),
            )
        )
    elapsed = time.time() - t0
    stats = summarize(eval_records, id2tok)
    out = {
        "label": label,
        "elapsed_sec": round(elapsed, 1),
        "utt_per_sec": round(len(records) / elapsed, 1) if elapsed > 0 else None,
        "per": stats["per"],
        "per_by_source": stats.get("per_by_source"),
        "speaker_per_mean": stats.get("speaker_per_mean"),
        "speaker_per_p95": stats.get("speaker_per_p95"),
    }
    print(
        f"[{label:<24}] PER {stats['per']:.4f}  "
        f"seoul {stats.get('per_by_source', {}).get('seoul', float('nan')):.4f}  "
        f"zeroth {stats.get('per_by_source', {}).get('zeroth_korean', float('nan')):.4f}  "
        f"({elapsed:.1f}s, {len(records) / elapsed:.1f} utt/s)"
    )
    return out


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--checkpoint", required=True, type=Path)
    p.add_argument(
        "--manifest",
        type=Path,
        default=Path("data/dataset_build/artifacts/combined/manifest_val.jsonl"),
    )
    p.add_argument(
        "--train-manifest",
        type=Path,
        default=Path("data/dataset_build/artifacts/combined/manifest_train.jsonl"),
        help="Source of phoneme sequences for LM training.",
    )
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
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--batch-size", type=int, default=16)
    p.add_argument("--limit", type=int, default=None,
                   help="Cap on # utts (for pilot). None = full split.")
    p.add_argument("--max-duration", type=float, default=12.0)
    p.add_argument("--lm-order", type=int, default=4)
    p.add_argument("--beam-width", type=int, default=32)
    p.add_argument("--top-k", type=int, default=None,
                   help="Restrict beam expansion to top-K vocab per frame.")
    p.add_argument("--alpha", type=float, nargs="+", default=[0.5],
                   help="LM weights to sweep.")
    p.add_argument("--beta", type=float, nargs="+", default=[0.0],
                   help="Length bonus values to sweep.")
    p.add_argument(
        "--logits-cache",
        type=Path,
        default=None,
        help="Path to pickle the forward-pass logits. "
             "Default: outputs/stage7/<manifest_stem>_logits.pkl",
    )
    p.add_argument(
        "--lm-cache",
        type=Path,
        default=Path("outputs/stage7/phoneme_4gram_lm.json"),
    )
    p.add_argument(
        "--out",
        type=Path,
        default=Path("outputs/stage7/stage7_results.json"),
    )
    args = p.parse_args()

    # Vocab
    with args.vocab.open() as f:
        vocab = json.load(f)
    blank_id = vocab["<pad>"]
    id2tok = {i: t for t, i in vocab.items()}

    # LM
    if args.lm_cache.exists():
        print(f"loading cached LM from {args.lm_cache}")
        lm = PhonemeNgramLM.load(args.lm_cache)
        print(f"  stats={lm.stats()}")
    else:
        lm = build_lm(args.train_manifest, order=args.lm_order)
        args.lm_cache.parent.mkdir(parents=True, exist_ok=True)
        lm.save(args.lm_cache)
        print(f"  wrote LM to {args.lm_cache}")

    # Eval manifest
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
            if args.limit is not None and len(records) >= args.limit:
                break
    print(f"eval: {len(records)} utts from {args.manifest}")

    # Logits cache
    logits_cache = args.logits_cache or Path(
        f"outputs/stage7/{args.manifest.stem}_logits.pkl"
    )
    if args.limit is not None:
        # Don't reuse a cache built for a different subset.
        logits_cache = logits_cache.with_name(
            f"{logits_cache.stem}_limit{args.limit}{logits_cache.suffix}"
        )
    logits_list, labels_list = cache_logits(
        records,
        checkpoint=args.checkpoint,
        vocab_path=args.vocab,
        device=args.device,
        batch_size=args.batch_size,
        data_root=args.data_root,
        seoul_prefix=args.seoul_prefix,
        out_path=logits_cache,
    )

    # --- decode + score ---
    results: list[dict] = []

    # Baseline 1: greedy (matches Stage 8 eval_split.py path)
    results.append(decode_and_score(
        records, logits_list, labels_list, vocab, id2tok,
        label="greedy",
        decoder_fn=lambda L: ctc_greedy_decode([L.argmax(axis=-1)], blank_id=blank_id)[0],
    ))

    # Baseline 2: beam search, no LM (alpha=0)
    results.append(decode_and_score(
        records, logits_list, labels_list, vocab, id2tok,
        label=f"beam-noLM w={args.beam_width}",
        decoder_fn=lambda L: beam_decode(
            L, blank_id=blank_id, id2tok=id2tok,
            beam_width=args.beam_width, lm=None,
            alpha=0.0, beta=0.0, top_k=args.top_k,
        ),
    ))

    # LM sweep
    for alpha in args.alpha:
        for beta in args.beta:
            label = f"beam+LM α={alpha} β={beta} w={args.beam_width}"
            results.append(decode_and_score(
                records, logits_list, labels_list, vocab, id2tok,
                label=label,
                decoder_fn=lambda L, a=alpha, b=beta: beam_decode(
                    L, blank_id=blank_id, id2tok=id2tok,
                    beam_width=args.beam_width, lm=lm,
                    alpha=a, beta=b, top_k=args.top_k,
                ),
            ))

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({
        "checkpoint": str(args.checkpoint),
        "manifest": str(args.manifest),
        "n_utts": len(records),
        "beam_width": args.beam_width,
        "top_k": args.top_k,
        "lm_order": args.lm_order,
        "results": results,
    }, indent=2))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
