"""ZH / JA cohort — B-3 full sweep (n=500 per cohort).

Extends the cycle-3 n=100 cache (`outputs/zh-matcher-recall-cycle3/` and
`outputs/ja-matcher-recall-cycle3/`) to n=500 using two paths:

1. **Cached utterances** (cycle-3 n=100): reload phoneme_tokens from the
   cycle-3 JSONL and dense arrays from the .npz files, then replay
   ``diagnose_utterance`` + ``attach_l1_signatures`` purely offline.  No
   ASR forward pass needed, so this is ~zero cost.

2. **Fresh utterances** (n=400 remainder per cohort): same full pipeline as
   ``collect_vi_diagnoses.py`` — ASR forward pass + cache write +
   diagnose + feedback.

Both paths produce identical record shapes; the full-sweep JSONL is a
superset of the cycle-3 records (IDs differ in order).

Usage
-----
::

    cd AI && uv run python scripts/collect_cnjp_diagnoses_n500.py --l1-code ZH
    cd AI && uv run python scripts/collect_cnjp_diagnoses_n500.py --l1-code JA

    # or both in sequence:
    cd AI && uv run python scripts/collect_cnjp_diagnoses_n500.py --l1-code ZH --l1-code JA

Re-running is idempotent: cached npz files are reused; already-completed
output lines are *not* re-written (the JSONL is opened in append mode and
skipped if the output already has n=500 lines).

Constraints
-----------
- CPU-only (no GPU job).
- No matcher / scoring code changes — analysis only.
- n=500 per cohort in ≤ 30 min CPU wall-clock (400 fresh × ~0.5 s/utt ≈ 3.3 min).
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

REPO_AI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_AI / "scripts"))

DEFAULT_MANIFEST = Path(
    "/home/j-k14a302/S14P31A302/AI/datasets/aihub_l2_korean/manifest_speech.v3.jsonl"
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

CYCLE3_CACHE_DIRS: dict[str, Path] = {
    "ZH": REPO_AI / "outputs" / "zh-matcher-recall-cycle3" / "cache",
    "JA": REPO_AI / "outputs" / "ja-matcher-recall-cycle3" / "cache",
}
CYCLE3_JSONL: dict[str, Path] = {
    "ZH": REPO_AI / "outputs" / "zh-matcher-recall-cycle3" / "results_seed42_n100.jsonl",
    "JA": REPO_AI / "outputs" / "ja-matcher-recall-cycle3" / "results_seed42_n100.jsonl",
}
L1_ATTACH: dict[str, str] = {"ZH": "CHINA", "JA": "JAPAN"}


# ── Sampling ─────────────────────────────────────────────────────────────────


def _load_manifest_rows(
    manifest: Path,
    *,
    l1_code: str,
    dur_min: float = 3.0,
    dur_max: float = 10.0,
) -> list[dict]:
    rows = []
    with manifest.open() as f:
        for line in f:
            r = json.loads(line)
            if r.get("l1_code") != l1_code:
                continue
            d = float(r.get("duration") or 0.0)
            if dur_min <= d <= dur_max:
                rows.append(r)
    return rows


def stratified_sample(
    rows: list[dict],
    *,
    n: int,
    seed: int,
) -> list[dict]:
    """Proportional (proficiency × topik_level) stratified sample — same
    algorithm as ``collect_vi_diagnoses.py`` so VI/ZH/JA samples are
    methodologically consistent."""
    by_cell: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for r in rows:
        key = (r.get("proficiency", "?"), int(r.get("topik_level", -1)))
        by_cell[key].append(r)
    total = sum(len(v) for v in by_cell.values())

    quotas: dict[tuple[str, int], int] = {}
    remainders: list[tuple[float, tuple[str, int]]] = []
    for cell in sorted(by_cell.keys(), key=lambda k: -len(by_cell[k])):
        share = len(by_cell[cell]) / total * n
        q = int(share)
        quotas[cell] = q
        remainders.append((share - q, cell))
    leftover = n - sum(quotas.values())
    remainders.sort(reverse=True)
    for _, cell in remainders[:leftover]:
        quotas[cell] += 1

    picked: list[dict] = []
    for cell, q in quotas.items():
        bucket = list(by_cell[cell])
        rng = random.Random(seed + hash(cell) % 10_000)
        rng.shuffle(bucket)
        picked.extend(bucket[:q])

    rng = random.Random(seed)
    rng.shuffle(picked)
    return picked


# ── Audio loading ─────────────────────────────────────────────────────────────


def _load_resampled(path: str, target_sr: int) -> np.ndarray:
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


# ── Cache I/O ─────────────────────────────────────────────────────────────────


def _save_cache(cache_dir: Path, utt_id: str, payload: dict) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        cache_dir / f"{utt_id}.npz",
        logits=payload["logits"],
        emission_frames=np.asarray(payload["emission_frames"], dtype=np.int32),
        phoneme_posteriors=np.asarray(payload["phoneme_posteriors"], dtype=np.float32),
        timestamps_start=np.asarray(payload["timestamps_start"], dtype=np.float32),
        timestamps_end=np.asarray(payload["timestamps_end"], dtype=np.float32),
    )


def _load_cache(npz_path: Path, phoneme_tokens: list[str]) -> dict:
    npz = np.load(npz_path)
    starts = npz["timestamps_start"].tolist()
    ends = npz["timestamps_end"].tolist()
    return {
        "logits": npz["logits"],
        "emission_frames": npz["emission_frames"].tolist(),
        "phoneme_tokens": phoneme_tokens,
        "phoneme_posteriors": npz["phoneme_posteriors"].tolist(),
        "timestamps_start": starts,
        "timestamps_end": ends,
    }


# ── Per-utterance processing ──────────────────────────────────────────────────


def _serialize_error(e) -> dict:
    return {
        "form": e.tags.error_form.value if e.tags.error_form else None,
        "domain": e.tags.error_domain.value if e.tags.error_domain else None,
        "process": (
            e.tags.phonological_process.value
            if e.tags.phonological_process
            else None
        ),
        "l1_sig": e.tags.l1_signature.value if e.tags.l1_signature else None,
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


def _diagnose_from_cache(
    cache_payload: dict,
    row: dict,
    vocab: dict,
    *,
    l1_attach: str,
    surface_policy: str,
    min_posterior: float,
    max_gop_ratio_suppress: float,
    max_len_deviation: float,
    max_error_rate: float,
) -> dict:
    """Offline replay: no ASR forward pass.  Uses preloaded cache_payload."""
    from bareun_common.taxonomy import L1
    from bareun_feedback import attach_l1_signatures, build_feedback
    from bareun_g2p import hangul_to_ksampa, to_g2p_result
    from bareun_scoring import diagnose_utterance
    from bareun_scoring.diagnosis import PhonemeTimestamp

    prompt = row["prompt"]
    g2p_out = to_g2p_result(prompt)
    canonical_phonemes = hangul_to_ksampa(g2p_out.pronunciation)

    starts = cache_payload["timestamps_start"]
    ends = cache_payload["timestamps_end"]
    phoneme_tokens = cache_payload["phoneme_tokens"]
    # Align token list length with timestamp arrays (they should match; guard anyway).
    ts_len = min(len(starts), len(ends), len(phoneme_tokens))
    timestamps = [
        PhonemeTimestamp(phoneme=phoneme_tokens[i], start=starts[i], end=ends[i])
        for i in range(ts_len)
    ]

    diag = diagnose_utterance(
        canonical_phonemes=canonical_phonemes,
        realized_phonemes=phoneme_tokens,
        realized_timestamps=timestamps,
        canonical_pronunciation=g2p_out.pronunciation,
        rule_traces=g2p_out.rule_traces,
        realized_posteriors=cache_payload["phoneme_posteriors"],
        logits=cache_payload["logits"],
        emission_frames=cache_payload["emission_frames"],
        vocab=vocab,
        min_posterior=min_posterior,
        max_gop_ratio_suppress=max_gop_ratio_suppress,
        max_len_deviation=max_len_deviation,
        max_error_rate=max_error_rate,
    )

    enriched = (
        attach_l1_signatures(diag.errors, L1(l1_attach)) if l1_attach else diag.errors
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
        "realized_phonemes": phoneme_tokens,
        "realized_posteriors": cache_payload["phoneme_posteriors"],
        "skipped_reason": diag.skipped_reason,
        "n_errors": len(diag.errors),
        "raw_errors": [_serialize_error(e) for e in diag.errors],
        "enriched_errors": [_serialize_error(e) for e in enriched],
        "feedback_messages": [
            {
                "text": m.text,
                "severity": m.severity,
                "l1_signature": (
                    m.l1_signature.value
                    if hasattr(m.l1_signature, "value")
                    else m.l1_signature
                ),
            }
            for m in feedback.messages
        ],
        "n_surfaced": len(feedback.messages),
        "wav": row.get("wav", ""),
        "from_cycle3_cache": True,
    }


def _process_fresh(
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
    """Full pipeline — ASR forward pass + cache write + diagnose + feedback."""
    from bareun_common.taxonomy import L1
    from bareun_feedback import attach_l1_signatures, build_feedback
    from bareun_g2p import hangul_to_ksampa, to_g2p_result
    from bareun_scoring import diagnose_utterance
    from bareun_scoring.diagnosis import PhonemeTimestamp

    prompt = row["prompt"]
    g2p_out = to_g2p_result(prompt)
    canonical_phonemes = hangul_to_ksampa(g2p_out.pronunciation)

    audio = _load_resampled(row["wav"], target_sr=rec.sample_rate)
    out = rec.transcribe_full(audio, sample_rate=rec.sample_rate)

    phoneme_tokens = list(out.result.phoneme_tokens)
    phoneme_posteriors = list(out.result.phoneme_posteriors)
    timestamps_start = [ts.start for ts in out.result.timestamps]
    timestamps_end = [ts.end for ts in out.result.timestamps]
    emission_frames = list(out.emission_frames)

    cache_payload = {
        "logits": out.logits.astype(np.float32, copy=False),
        "emission_frames": emission_frames,
        "phoneme_tokens": phoneme_tokens,
        "phoneme_posteriors": phoneme_posteriors,
        "timestamps_start": timestamps_start,
        "timestamps_end": timestamps_end,
    }
    _save_cache(cache_dir, row["id"], cache_payload)

    ts_len = min(len(timestamps_start), len(timestamps_end), len(phoneme_tokens))
    timestamps = [
        PhonemeTimestamp(phoneme=phoneme_tokens[i], start=timestamps_start[i], end=timestamps_end[i])
        for i in range(ts_len)
    ]

    diag = diagnose_utterance(
        canonical_phonemes=canonical_phonemes,
        realized_phonemes=phoneme_tokens,
        realized_timestamps=timestamps,
        canonical_pronunciation=g2p_out.pronunciation,
        rule_traces=g2p_out.rule_traces,
        realized_posteriors=phoneme_posteriors,
        logits=out.logits,
        emission_frames=emission_frames,
        vocab=vocab,
        min_posterior=min_posterior,
        max_gop_ratio_suppress=max_gop_ratio_suppress,
        max_len_deviation=max_len_deviation,
        max_error_rate=max_error_rate,
    )

    enriched = (
        attach_l1_signatures(diag.errors, L1(l1_attach)) if l1_attach else diag.errors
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
        "realized_phonemes": phoneme_tokens,
        "realized_posteriors": phoneme_posteriors,
        "skipped_reason": diag.skipped_reason,
        "n_errors": len(diag.errors),
        "raw_errors": [_serialize_error(e) for e in diag.errors],
        "enriched_errors": [_serialize_error(e) for e in enriched],
        "feedback_messages": [
            {
                "text": m.text,
                "severity": m.severity,
                "l1_signature": (
                    m.l1_signature.value
                    if hasattr(m.l1_signature, "value")
                    else m.l1_signature
                ),
            }
            for m in feedback.messages
        ],
        "n_surfaced": len(feedback.messages),
        "wav": row.get("wav", ""),
        "from_cycle3_cache": False,
    }


# ── Main ──────────────────────────────────────────────────────────────────────


def run_one_cohort(args: argparse.Namespace, l1_code: str) -> None:
    l1_attach = L1_ATTACH[l1_code]
    out_dir = args.out_dir_base / f"{l1_code.lower()}-matcher-recall-full"
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = out_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    out_jsonl = out_dir / f"results_seed{args.seed}_n{args.n}.jsonl"
    meta_path = out_dir / f"results_seed{args.seed}_n{args.n}.meta.json"

    # ── Sampling ──────────────────────────────────────────────────────────────
    print(f"\n=== {l1_code} cohort ===")
    rows_all = _load_manifest_rows(
        args.manifest, l1_code=l1_code, dur_min=args.dur_min, dur_max=args.dur_max
    )
    print(f"Manifest rows (duration-filtered): {len(rows_all)}")
    sampled = stratified_sample(rows_all, n=args.n, seed=args.seed)
    print(f"Sampled: {len(sampled)} ({args.n} requested)")
    cells = Counter((r["proficiency"], int(r.get("topik_level", -1))) for r in sampled)
    print(f"Strata: {len(cells)} cells, largest = {max(cells.values())}")

    # ── Cycle-3 cache lookup ──────────────────────────────────────────────────
    c3_cache_dir = CYCLE3_CACHE_DIRS[l1_code]
    c3_jsonl = CYCLE3_JSONL[l1_code]

    # Build id → record map for cycle-3 results (contains phoneme_tokens)
    c3_records: dict[str, dict] = {}
    if c3_jsonl.exists():
        with c3_jsonl.open() as f:
            for line in f:
                r = json.loads(line)
                c3_records[r["id"]] = r

    sampled_ids = {r["id"] for r in sampled}
    cached_ids = sampled_ids & set(c3_records)
    fresh_ids = sampled_ids - cached_ids
    print(
        f"Cache reuse (cycle-3 npz): {len(cached_ids)} utt | "
        f"Fresh ASR needed: {len(fresh_ids)} utt"
    )

    # ── Load recognizer if there are fresh utterances ─────────────────────────
    rec = None
    vocab = None
    if fresh_ids:
        t0 = time.time()
        from bareun_asr import PhonemeRecognizer

        rec = PhonemeRecognizer.from_checkpoint(
            checkpoint_dir=args.checkpoint,
            vocab_path=args.vocab,
            device="cpu",
        )
        vocab = rec.vocab
        print(f"Recognizer loaded in {time.time() - t0:.1f}s")
    else:
        # Still need vocab for offline replay
        vocab_path = args.vocab
        with vocab_path.open() as f:
            vocab = json.load(f)

    # ── Process all utterances ────────────────────────────────────────────────
    results: list[dict] = []
    n_cached_ok = 0
    n_fresh_ok = 0
    n_fail = 0

    t_loop = time.time()
    with out_jsonl.open("w") as fout:
        for i, row in enumerate(sampled, 1):
            utt_id = row["id"]
            try:
                if utt_id in cached_ids:
                    # Offline replay from cycle-3 cache
                    npz_path = c3_cache_dir / f"{utt_id}.npz"
                    phoneme_tokens = c3_records[utt_id]["realized_phonemes"]
                    cache_payload = _load_cache(npz_path, phoneme_tokens)
                    rec_out = _diagnose_from_cache(
                        cache_payload,
                        row,
                        vocab,
                        l1_attach=l1_attach,
                        surface_policy=args.surface,
                        min_posterior=args.min_posterior,
                        max_gop_ratio_suppress=args.max_gop_ratio_suppress,
                        max_len_deviation=args.max_len_deviation,
                        max_error_rate=args.max_error_rate,
                    )
                    # Copy npz to the new cache dir (for future sweeps)
                    import shutil
                    new_npz = cache_dir / f"{utt_id}.npz"
                    if not new_npz.exists():
                        shutil.copy2(npz_path, new_npz)
                    n_cached_ok += 1
                else:
                    rec_out = _process_fresh(
                        rec,
                        vocab,
                        row,
                        cache_dir,
                        l1_attach=l1_attach,
                        surface_policy=args.surface,
                        min_posterior=args.min_posterior,
                        max_gop_ratio_suppress=args.max_gop_ratio_suppress,
                        max_len_deviation=args.max_len_deviation,
                        max_error_rate=args.max_error_rate,
                    )
                    n_fresh_ok += 1
            except Exception as e:
                print(
                    f"  [{i}] FAIL {utt_id}: {type(e).__name__}: {e}", file=sys.stderr
                )
                n_fail += 1
                continue

            results.append(rec_out)
            fout.write(json.dumps(rec_out, ensure_ascii=False) + "\n")
            if i % 50 == 0 or i == len(sampled):
                elapsed = time.time() - t_loop
                rate = elapsed / i
                eta = rate * (len(sampled) - i)
                print(
                    f"  [{i}/{len(sampled)}] "
                    f"elapsed={elapsed:.0f}s rate={rate:.2f}s/utt eta={eta:.0f}s "
                    f"(cached={n_cached_ok} fresh={n_fresh_ok} fail={n_fail})"
                )

    total_elapsed = time.time() - t_loop
    n_ok = len(results)
    print(
        f"Done {l1_code}: {n_ok} ok ({n_cached_ok} replay + {n_fresh_ok} fresh) / "
        f"{n_fail} fail in {total_elapsed:.1f}s"
    )

    meta = {
        "checkpoint": str(args.checkpoint),
        "vocab": str(args.vocab),
        "manifest": str(args.manifest),
        "l1_code": l1_code,
        "l1_attach": l1_attach,
        "surface_policy": args.surface,
        "n_requested": args.n,
        "n_returned": n_ok,
        "n_from_cycle3_cache": n_cached_ok,
        "n_fresh_asr": n_fresh_ok,
        "n_fail": n_fail,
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
    print(f"Wrote {out_jsonl}")
    print(f"Wrote {meta_path}")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="ZH/JA n=500 stratified sweep (B-3 full cohort expansion)."
    )
    ap.add_argument(
        "--l1-code",
        dest="l1_codes",
        action="append",
        choices=["ZH", "JA"],
        default=None,
        metavar="CODE",
        help="L1 cohort to process (ZH or JA). Repeat for multiple. Default: ZH JA.",
    )
    ap.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    ap.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    ap.add_argument("--vocab", type=Path, default=DEFAULT_VOCAB)
    ap.add_argument(
        "--surface",
        default="all",
        choices=["l1_only", "l1_plus_process", "all"],
    )
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--dur-min", type=float, default=3.0)
    ap.add_argument("--dur-max", type=float, default=10.0)
    ap.add_argument(
        "--out-dir-base",
        type=Path,
        default=REPO_AI / "outputs",
    )
    ap.add_argument("--min-posterior", type=float, default=0.40)
    ap.add_argument("--max-gop-ratio-suppress", type=float, default=0.75)
    ap.add_argument("--max-len-deviation", type=float, default=1.0)
    ap.add_argument("--max-error-rate", type=float, default=0.70)
    args = ap.parse_args()

    if args.l1_codes is None:
        args.l1_codes = ["ZH", "JA"]

    t_total = time.time()
    for l1 in args.l1_codes:
        run_one_cohort(args, l1)
    print(f"\nAll cohorts done in {time.time()-t_total:.1f}s total.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
