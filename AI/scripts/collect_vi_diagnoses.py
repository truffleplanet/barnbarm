"""Collect diagnose_e2e-style results on a stratified VI subsample.

Stage 1 of B-3 / B-2:
  1. Stratified-sample VI utterances from
     ``AI/datasets/aihub_l2_korean/manifest_speech.v2.jsonl``
     (proficiency × topik_level proportional, duration 3-10s, seed=42).
  2. For each utterance run wav2vec2 forward + diagnose_utterance once
     under the *current* scoring defaults and dump:
       - ASR raw state (logits + tokens + posteriors + emission frames +
         timestamps) into a per-utt ``.npz`` cache so the offline B-2
         threshold sweep can re-run :func:`diagnose_utterance` later
         without touching the model.
       - canonical phonemes / rule traces from G2P (cheap, but cached so
         the sweep stays a pure-CPU + pure-CPython pass).
       - The default-threshold diagnosis result (errors, l1_signatures,
         feedback messages) so the B-3 doc can analyze recall directly
         off this file.

The output is a JSONL with one record per utterance plus a sibling
``cache/`` directory holding the dense per-utt arrays.

Usage
-----
::

    cd AI && VIRTUAL_ENV= uv run python scripts/collect_vi_diagnoses.py \
        --n 200 --seed 42 \
        --out-dir outputs/vi-matcher-recall-full

Re-running with the same out-dir + seed reuses cached ASR (it just
hashes (utt_id, checkpoint_path)).

No GPU, no training, no production threshold changes — read-only ASR
forward + offline scoring.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np

REPO_AI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_AI / "scripts"))

DEFAULT_MANIFEST = (
    REPO_AI / "datasets" / "aihub_l2_korean" / "manifest_speech.v2.jsonl"
)
DEFAULT_CHECKPOINT = Path(
    "/home/j-k14a302/S14P31A302/AI/outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075"
)
DEFAULT_VOCAB = (
    Path("/home/j-k14a302/S14P31A302/AI/data")
    / "dataset_build"
    / "artifacts"
    / "combined"
    / "vocab.json"
)


# ----- sampling -------------------------------------------------------------


@dataclass(frozen=True)
class SampleRow:
    id: str
    wav: str
    prompt: str
    orthographic: str
    speaker: str
    l1_code: str
    proficiency: str
    topik_level: int
    duration: float


def _load_manifest_rows(
    manifest: Path,
    *,
    l1_code: str,
    dur_min: float,
    dur_max: float,
) -> list[dict]:
    rows = []
    with manifest.open() as f:
        for line in f:
            r = json.loads(line)
            if r.get("l1_code") != l1_code:
                continue
            d = float(r.get("duration") or 0.0)
            if not (dur_min <= d <= dur_max):
                continue
            rows.append(r)
    return rows


def stratified_sample(
    rows: list[dict],
    *,
    n: int,
    seed: int,
) -> list[dict]:
    """Proportional-allocation strata over (proficiency, topik_level).

    Largest single cell (Beginner / TOPIK 0) holds ~half the records;
    proportional allocation faithfully reproduces that imbalance so the
    sample is a representative slice of *what learners actually look
    like in the corpus*, not a synthetic balanced view.

    Within each stratum we take a deterministic random shuffle (seed +
    stratum offset) and slice the first k_h items.
    """
    by_cell: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for r in rows:
        key = (r.get("proficiency", "?"), int(r.get("topik_level", -1)))
        by_cell[key].append(r)
    total = sum(len(v) for v in by_cell.values())

    # First pass: integer floor allocations.
    quotas: dict[tuple[str, int], int] = {}
    remainders: list[tuple[float, tuple[str, int]]] = []
    cells = sorted(by_cell.keys(), key=lambda k: -len(by_cell[k]))
    for cell in cells:
        share = len(by_cell[cell]) / total * n
        q = int(share)
        quotas[cell] = q
        remainders.append((share - q, cell))
    leftover = n - sum(quotas.values())
    # Largest-remainder method to assign leftover slots.
    remainders.sort(reverse=True)
    for _, cell in remainders[:leftover]:
        quotas[cell] += 1

    picked: list[dict] = []
    for cell, q in quotas.items():
        bucket = list(by_cell[cell])
        rng = random.Random(seed + hash(cell) % 10_000)
        rng.shuffle(bucket)
        picked.extend(bucket[:q])
    # Stable final shuffle so iteration order isn't strictly cell-grouped.
    rng = random.Random(seed)
    rng.shuffle(picked)
    return picked


# ----- inference + diagnosis -----------------------------------------------


def _load_resampled(path: str, target_sr: int) -> np.ndarray:
    """Same helper eval_golden.py uses — AIHub L2 is 48 kHz.

    Accepts both absolute filesystem paths (VI cohort, v2) and zip URIs
    (``zip://<abs>!/<inner>``) emitted by the cn_jp speech manifest
    (v3). For zip URIs we read the entry into BytesIO before handing it
    to soundfile.
    """
    import io
    import zipfile

    import soundfile as sf
    import torch
    import torchaudio.functional as AF

    if path.startswith("zip://"):
        zip_part, inner = path[len("zip://"):].split("!/", 1)
        with zipfile.ZipFile(zip_part) as z:
            try:
                raw = z.read("/" + inner)
            except KeyError:
                raw = z.read(inner)
        audio, sr = sf.read(io.BytesIO(raw), dtype="float32")
    else:
        audio, sr = sf.read(path, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != target_sr:
        t = torch.from_numpy(audio).unsqueeze(0)
        t = AF.resample(t, sr, target_sr)
        audio = t.squeeze(0).numpy().astype(np.float32)
    return audio


def _save_cache(cache_dir: Path, utt_id: str, payload: dict) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    p = cache_dir / f"{utt_id}.npz"
    np.savez_compressed(
        p,
        logits=payload["logits"],
        emission_frames=np.asarray(payload["emission_frames"], dtype=np.int32),
        phoneme_posteriors=np.asarray(
            payload["phoneme_posteriors"], dtype=np.float32
        ),
        timestamps_start=np.asarray(payload["timestamps_start"], dtype=np.float32),
        timestamps_end=np.asarray(payload["timestamps_end"], dtype=np.float32),
    )
    return p


def _process_one(
    rec,
    vocab: dict,
    row: dict,
    cache_dir: Path,
    *,
    l1_attach: str,
    surface_policy: str,
    min_posterior: float,
    max_gop_ratio_suppress: float,
    max_len_deviation: float,
    max_error_rate: float,
) -> dict:
    """Run the full pipeline once; return a serializable record."""
    from bareun_common.taxonomy import L1
    from bareun_feedback import attach_l1_signatures, build_feedback
    from bareun_g2p import hangul_to_ksampa, to_g2p_result
    from bareun_scoring import diagnose_utterance

    prompt = row["prompt"]
    g2p_out = to_g2p_result(prompt)
    canonical_phonemes = hangul_to_ksampa(g2p_out.pronunciation)

    audio = _load_resampled(row["wav"], target_sr=rec.sample_rate)
    out = rec.transcribe_full(audio, sample_rate=rec.sample_rate)

    cache_payload = {
        "logits": out.logits.astype(np.float32, copy=False),
        "emission_frames": list(out.emission_frames),
        "phoneme_tokens": list(out.result.phoneme_tokens),
        "phoneme_posteriors": list(out.result.phoneme_posteriors),
        "timestamps_start": [ts.start for ts in out.result.timestamps],
        "timestamps_end": [ts.end for ts in out.result.timestamps],
    }
    _save_cache(cache_dir, row["id"], cache_payload)

    diag = diagnose_utterance(
        canonical_phonemes=canonical_phonemes,
        realized_phonemes=cache_payload["phoneme_tokens"],
        realized_timestamps=out.result.timestamps,
        canonical_pronunciation=g2p_out.pronunciation,
        rule_traces=g2p_out.rule_traces,
        realized_posteriors=cache_payload["phoneme_posteriors"],
        logits=out.logits,
        emission_frames=out.emission_frames,
        vocab=vocab,
        min_posterior=min_posterior,
        max_gop_ratio_suppress=max_gop_ratio_suppress,
        max_len_deviation=max_len_deviation,
        max_error_rate=max_error_rate,
    )

    enriched = (
        attach_l1_signatures(diag.errors, L1(l1_attach))
        if l1_attach
        else diag.errors
    )
    feedback = build_feedback(
        errors=enriched, input_text=prompt, surface_policy=surface_policy
    )

    return {
        "id": row["id"],
        "speaker": row.get("speaker"),
        "l1_code": row.get("l1_code"),
        "proficiency": row.get("proficiency"),
        "topik_level": row.get("topik_level"),
        "duration": row.get("duration"),
        "prompt": prompt,
        "orthographic": row.get("orthographic"),
        "g2p_pronunciation": g2p_out.pronunciation,
        "canonical_phonemes": canonical_phonemes,
        "realized_phonemes": cache_payload["phoneme_tokens"],
        "realized_posteriors": cache_payload["phoneme_posteriors"],
        "skipped_reason": diag.skipped_reason,
        "n_errors": len(diag.errors),
        # All raw errors *and* the L1-enriched view — recall analysis
        # needs to know how many raw errors became l1-signature-tagged.
        "raw_errors": [_serialize_error(e) for e in diag.errors],
        "enriched_errors": [_serialize_error(e) for e in enriched],
        "feedback_messages": [
            {"text": m.text, "severity": m.severity, "l1_signature": (
                m.l1_signature.value if hasattr(m.l1_signature, "value")
                else m.l1_signature
            )}
            for m in feedback.messages
        ],
        "n_surfaced": len(feedback.messages),
        "wav": row["wav"],
    }


def _serialize_error(e) -> dict:
    return {
        "form": e.tags.error_form.value if e.tags.error_form else None,
        "domain": e.tags.error_domain.value if e.tags.error_domain else None,
        "process": (
            e.tags.phonological_process.value
            if e.tags.phonological_process
            else None
        ),
        "l1_sig": (
            e.tags.l1_signature.value if e.tags.l1_signature else None
        ),
        "op": e.op.op,
        "canon": e.op.canon,
        "realized": e.op.realized,
        "canon_idx": e.op.canon_idx,
        "real_idx": e.op.real_idx,
        "asr_post": e.asr_posterior,
        "canon_post": e.canonical_posterior,
        "syllable_idx": e.canonical_syllable_index,
        "syllable_pos": (
            e.canonical_syllable_position.value
            if hasattr(e.canonical_syllable_position, "value")
            else e.canonical_syllable_position
        ),
    }


# ----- main -----------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    ap.add_argument("--vocab", type=Path, default=DEFAULT_VOCAB)
    ap.add_argument("--l1-code", default="VI")
    ap.add_argument("--l1-attach", default="VIETNAM")
    ap.add_argument(
        "--surface", default="all",
        choices=["l1_only", "l1_plus_process", "all"],
    )
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--dur-min", type=float, default=3.0)
    ap.add_argument("--dur-max", type=float, default=10.0)
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_AI / "outputs" / "vi-matcher-recall-full",
    )
    ap.add_argument("--min-posterior", type=float, default=0.40)
    ap.add_argument("--max-gop-ratio-suppress", type=float, default=0.75)
    ap.add_argument("--max-len-deviation", type=float, default=1.0)
    ap.add_argument("--max-error-rate", type=float, default=0.70)
    ap.add_argument("--max-utterances", type=int, default=None,
                    help="hard cap (after sampling) for quick smoke runs")
    args = ap.parse_args()

    print(f"manifest: {args.manifest}")
    print(f"checkpoint: {args.checkpoint}")
    rows_all = _load_manifest_rows(
        args.manifest,
        l1_code=args.l1_code,
        dur_min=args.dur_min,
        dur_max=args.dur_max,
    )
    print(f"VI utterances after duration filter: {len(rows_all)}")
    sampled = stratified_sample(rows_all, n=args.n, seed=args.seed)
    if args.max_utterances is not None:
        sampled = sampled[: args.max_utterances]
    print(f"sampled: {len(sampled)}")
    cells = Counter(
        (r["proficiency"], r["topik_level"]) for r in sampled
    )
    print(f"strata: {len(cells)} cells, largest = {max(cells.values())}")

    t0 = time.time()
    from bareun_asr import PhonemeRecognizer

    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=args.checkpoint,
        vocab_path=args.vocab,
        device="cpu",
    )
    vocab = rec.vocab
    print(f"recognizer loaded in {time.time()-t0:.1f}s")

    cache_dir = args.out_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    out_jsonl = args.out_dir / f"results_seed{args.seed}_n{len(sampled)}.jsonl"
    meta_path = args.out_dir / f"results_seed{args.seed}_n{len(sampled)}.meta.json"

    results: list[dict] = []
    t_loop = time.time()
    with out_jsonl.open("w") as fout:
        for i, row in enumerate(sampled, 1):
            try:
                rec_out = _process_one(
                    rec,
                    vocab,
                    row,
                    cache_dir,
                    l1_attach=args.l1_attach,
                    surface_policy=args.surface,
                    min_posterior=args.min_posterior,
                    max_gop_ratio_suppress=args.max_gop_ratio_suppress,
                    max_len_deviation=args.max_len_deviation,
                    max_error_rate=args.max_error_rate,
                )
            except Exception as e:  # log + skip — single-utt errors must not abort 200-utt run.
                print(f"[{i}] FAIL {row['id']}: {type(e).__name__}: {e}", file=sys.stderr)
                continue
            results.append(rec_out)
            fout.write(json.dumps(rec_out, ensure_ascii=False) + "\n")
            if i % 25 == 0 or i == len(sampled):
                elapsed = time.time() - t_loop
                rate = elapsed / i
                eta = rate * (len(sampled) - i)
                print(
                    f"  [{i}/{len(sampled)}] elapsed={elapsed:.0f}s rate={rate:.2f}s/utt eta={eta:.0f}s"
                )

    total_elapsed = time.time() - t_loop
    print(f"done: {len(results)} ok / {len(sampled) - len(results)} fail in {total_elapsed:.1f}s")

    meta = {
        "checkpoint": str(args.checkpoint),
        "vocab": str(args.vocab),
        "manifest": str(args.manifest),
        "l1_code": args.l1_code,
        "l1_attach": args.l1_attach,
        "surface_policy": args.surface,
        "n_requested": args.n,
        "n_returned": len(results),
        "dur_range": [args.dur_min, args.dur_max],
        "seed": args.seed,
        "thresholds": {
            "min_posterior": args.min_posterior,
            "max_gop_ratio_suppress": args.max_gop_ratio_suppress,
            "max_len_deviation": args.max_len_deviation,
            "max_error_rate": args.max_error_rate,
        },
        "strata": {f"{k[0]}|TOPIK{k[1]}": v for k, v in cells.items()},
        "elapsed_seconds": total_elapsed,
        "out_jsonl": str(out_jsonl),
        "cache_dir": str(cache_dir),
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    print(f"wrote {out_jsonl}\nwrote {meta_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
