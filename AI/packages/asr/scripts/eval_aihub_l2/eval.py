"""AIHub L2-Korean PER evaluation.

본 모델의 외국인 화자에 대한 phoneme 인식 성능을 L1 × proficiency × TOPIK
로 stratified로 측정. ``bareun_asr.metrics.summarize`` 를 그대로 재사용:
- ``EvalRecord.source`` = L1 코드 (VI / ZH / JA / ID / ...)
- ``EvalRecord.tier``   = proficiency (Beginner / Intermediate / Advance / Fluent)

PER뿐 아니라 per-phoneme err_rate, substitution confusion까지 함께 산출.

사용 예:
    python eval.py \
        --manifest AI/datasets/aihub_l2_korean/manifest.jsonl \
        --checkpoint AI/outputs/2026-05-08/09-10-41/checkpoints/checkpoint-49075 \
        --vocab AI/data/dataset_build/artifacts/combined/vocab.json \
        --device cuda:3 \
        --out AI/outputs/eval_aihub_l2/<run-id>.json
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
import torchaudio.functional as AF

from bareun_asr.inference import PhonemeRecognizer
from bareun_asr.metrics import (
    EvalRecord,
    confusion_matrix,
    per_phoneme_stats,
    summarize,
)


def load_manifest(path: Path, limit: int | None = None) -> list[dict]:
    recs: list[dict] = []
    with path.open() as f:
        for i, line in enumerate(f):
            if limit and i >= limit:
                break
            recs.append(json.loads(line))
    return recs


def tokens_to_ids(tokens: list[str], vocab: dict[str, int]) -> tuple[int, ...]:
    unk = vocab["<unk>"]
    return tuple(vocab.get(t, unk) for t in tokens)


def load_resampled(path: str, target_sr: int = 16000) -> np.ndarray:
    """AIHub L2 wav 파일은 48 kHz mono — 모델 expected 16 kHz로 다운샘플.

    bareun_common.audio.load_wav는 SR mismatch에 의도적으로 실패시키므로
    (코퍼스 경계에서 잡으려는 가드) 평가셋에서는 우회해서 in-process
    resample.
    """
    audio, sr = sf.read(path, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != target_sr:
        t = torch.from_numpy(audio).unsqueeze(0)
        t = AF.resample(t, sr, target_sr)
        audio = t.squeeze(0).numpy().astype(np.float32)
    return audio


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--checkpoint", type=Path, required=True)
    ap.add_argument("--vocab", type=Path, required=True)
    ap.add_argument("--device", default="cuda:3" if torch.cuda.is_available() else "cpu")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, default=None, help="첫 N개만 평가 (스모크용)")
    ap.add_argument(
        "--tier",
        choices=["proficiency", "topik_level", "recording_level"],
        default="proficiency",
        help="EvalRecord.tier에 무엇을 매핑할지",
    )
    args = ap.parse_args()

    print(f"loading manifest: {args.manifest}")
    records = load_manifest(args.manifest, args.limit)
    print(f"  → {len(records)} utterances")

    print(f"loading checkpoint: {args.checkpoint}")
    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=args.checkpoint,
        vocab_path=args.vocab,
        device=args.device,
        model_id=str(args.checkpoint),
    )
    vocab: dict[str, int] = rec.vocab
    id2tok: dict[int, str] = rec.id2tok
    print(f"  → vocab size {len(vocab)}, device {args.device}")
    print(f"  warmup: {rec.warmup()} ms")

    eval_recs: list[EvalRecord] = []
    t0 = time.time()
    for i, r in enumerate(records):
        try:
            audio = load_resampled(r["wav"], target_sr=rec.sample_rate)
            asr = rec.transcribe(audio, sample_rate=rec.sample_rate)
        except Exception as e:
            print(f"  [skip] {r['id']}: {e}")
            continue
        ref_ids = tokens_to_ids(r["ref_phones"], vocab)
        hyp_ids = tokens_to_ids(asr.phoneme_tokens, vocab)
        tier_val = str(r.get(args.tier, "unknown") or "unknown")
        eval_recs.append(
            EvalRecord(
                id=r["id"],
                ref_ids=ref_ids,
                hyp_ids=hyp_ids,
                source=r["l1_code"] or "unk",
                speaker=r["speaker"],
                tier=tier_val,
            )
        )
        if (i + 1) % 200 == 0:
            elapsed = time.time() - t0
            rate = (i + 1) / elapsed
            eta = (len(records) - i - 1) / rate if rate > 0 else 0
            print(f"  [{i+1}/{len(records)}]  {rate:.1f} utt/s  ETA {eta/60:.1f} min")
    print(f"finished {len(eval_recs)} utterances in {(time.time()-t0)/60:.1f} min")

    print("aggregating ...")
    summary = summarize(eval_recs, id2tok)
    phone_stats = per_phoneme_stats(eval_recs, id2tok)
    confusion = confusion_matrix(eval_recs, id2tok)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "manifest": str(args.manifest),
        "checkpoint": str(args.checkpoint),
        "n_utterances": len(eval_recs),
        "tier_field": args.tier,
        "summary": summary,
        "per_phoneme": phone_stats,
        "confusion_topk": sorted(
            ((f"{r}->{h}", c) for (r, h), c in confusion.items()),
            key=lambda kv: -kv[1],
        )[:50],
    }
    with args.out.open("w") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"wrote {args.out}")
    print(f"\noverall PER: {summary['per']:.4f}")
    print("PER by L1:")
    for k, v in sorted(
        summary["per_by_source"].items(), key=lambda kv: -kv[1]
    ):
        print(f"  {k:6s}  {v:.4f}")
    print(f"PER by {args.tier}:")
    for k, v in sorted(
        summary["per_by_tier"].items(), key=lambda kv: -kv[1]
    ):
        print(f"  {k:20s}  {v:.4f}")


if __name__ == "__main__":
    main()
