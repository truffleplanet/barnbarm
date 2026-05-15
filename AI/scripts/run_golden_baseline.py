"""Run the WS6 golden set through the current production defaults and
emit a baseline metrics table.

This is the entry point WS1 (scoring calibration) consults to see the
"before" picture; sweep_thresholds.py emits the "after" candidates.

Usage::

    cd AI && VIRTUAL_ENV= CUDA_VISIBLE_DEVICES=3 \
        uv run python scripts/run_golden_baseline.py

    # CPU-only path (works on dev laptop, just slow):
    cd AI && VIRTUAL_ENV= uv run python scripts/run_golden_baseline.py --device cpu

    # Rebuild logits cache from scratch:
    cd AI && VIRTUAL_ENV= CUDA_VISIBLE_DEVICES=3 \
        uv run python scripts/run_golden_baseline.py --rebuild-cache
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

# Allow ``python scripts/run_golden_baseline.py`` from AI/ root.
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

from bareun_common.logging_util import get_logger
from eval_golden import (  # noqa: E402 (path tweak above)
    DEFAULT_VOCAB,
    GOLDEN_CACHE,
    GOLDEN_DIR,
    GOLDEN_MANIFEST,
    aggregate,
    build_or_load_cache,
    diagnose_one_cached,
    format_table,
    load_manifest,
    resolve_default_checkpoint,
)

logger = get_logger(__name__)
_PROGRESS_INTERVAL = 10  # log progress every N utterances


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=GOLDEN_MANIFEST)
    ap.add_argument("--checkpoint", type=Path, default=None)
    ap.add_argument("--vocab", type=Path, default=DEFAULT_VOCAB)
    ap.add_argument(
        "--device",
        default=None,
        help="cuda / cpu / cuda:N (auto-detect when omitted)",
    )
    ap.add_argument("--rebuild-cache", action="store_true")
    ap.add_argument(
        "--min-posterior",
        type=float,
        default=None,
        help="Override DEFAULT_MIN_POSTERIOR. None = use scoring module default.",
    )
    ap.add_argument(
        "--surface-policy",
        choices=["l1_only", "l1_plus_process", "all"],
        default="l1_only",
    )
    ap.add_argument(
        "--out-json",
        type=Path,
        default=GOLDEN_DIR / "baseline_report.json",
    )
    args = ap.parse_args()

    checkpoint = args.checkpoint or resolve_default_checkpoint()
    rows = load_manifest(args.manifest)
    print(f"loaded {len(rows)} utterances from {args.manifest}")
    print(f"checkpoint: {checkpoint}")

    # Build cache (forward pass) — slow on first run, instant after.
    t_load = time.time()
    from bareun_asr import PhonemeRecognizer

    device = args.device
    if device is None:
        try:
            import torch

            device = "cuda:0" if torch.cuda.is_available() else "cpu"
        except Exception:
            device = "cpu"
    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=checkpoint, vocab_path=args.vocab, device=device
    )
    print(f"model loaded on {device} in {time.time() - t_load:.1f}s")

    t_cache = time.time()
    cache, timing = build_or_load_cache(rows, recognizer=rec, rebuild=args.rebuild_cache)
    elapsed = time.time() - t_cache
    print(
        f"cache: {int(timing['hits'])} hits / {int(timing['misses'])} misses "
        f"({elapsed:.1f}s wall: forwards={timing['miss_seconds']:.1f}s, "
        f"reloads={timing['hit_seconds']:.1f}s)"
    )

    # Resolve scoring threshold default if caller didn't override.
    min_posterior = args.min_posterior
    if min_posterior is None:
        from bareun_scoring.diagnosis import DEFAULT_MIN_POSTERIOR

        min_posterior = DEFAULT_MIN_POSTERIOR
    print(
        f"diagnosis: min_posterior={min_posterior:.2f}, surface_policy={args.surface_policy}"
    )

    # Diagnose all rows on cached logits — no GPU, pure CPU.
    t_diag = time.time()
    diagnosed = []
    n_skipped = 0
    for i, r in enumerate(rows, 1):
        cached = cache.get(r["id"])
        if cached is None:
            n_skipped += 1
            logger.warning(
                "golden baseline skip — cache miss after build",
                extra={
                    "sample_id": r.get("id"),
                    "learner_profile": r.get("learner_profile"),
                    "reason": "cache_miss",
                },
            )
            print(f"[skip] cache miss after build: {r['id']}")
            continue
        diagnosed.append(
            diagnose_one_cached(
                r,
                cached,
                vocab=rec.vocab,
                min_posterior=min_posterior,
                surface_policy=args.surface_policy,
            )
        )
        # Per-utterance INFO would be noise on 90-utt golden; emit every N.
        if i % _PROGRESS_INTERVAL == 0:
            logger.info(
                "golden baseline progress",
                extra={
                    "processed": i,
                    "total": len(rows),
                    "skipped": n_skipped,
                    "elapsed_s": round(time.time() - t_diag, 1),
                },
            )
    diag_elapsed = time.time() - t_diag
    logger.info(
        "golden baseline diagnose done",
        extra={
            "rows_processed": len(diagnosed),
            "rows_skipped": n_skipped,
            "elapsed_s": round(diag_elapsed, 1),
            "min_posterior": min_posterior,
            "surface_policy": args.surface_policy,
        },
    )
    print(f"diagnose: {len(diagnosed)} rows in {diag_elapsed:.1f}s")

    # Aggregate + print
    metrics = aggregate(diagnosed)
    table = format_table(metrics)
    print()
    print("=" * 80)
    print(
        f"Baseline @ min_posterior={min_posterior:.2f}, surface_policy={args.surface_policy}"
    )
    print("=" * 80)
    print(table)
    print()

    # Save the full diagnosed payload + metrics for downstream review.
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(
        json.dumps(
            {
                "config": {
                    "checkpoint": str(checkpoint),
                    "min_posterior": min_posterior,
                    "surface_policy": args.surface_policy,
                    "manifest": str(args.manifest),
                    "n_utterances": len(diagnosed),
                },
                "timing": {
                    **timing,
                    "diagnose_seconds": diag_elapsed,
                    "cache_total_seconds": elapsed,
                },
                "metrics": metrics,
                "rows": [
                    {
                        "id": d.id,
                        "learner_profile": d.learner_profile,
                        "skipped_reason": d.skipped_reason,
                        "n_errors": d.n_errors,
                        "n_surfaced": d.n_surfaced,
                        "n_l1_matched": d.n_l1_matched,
                        "user_pronunciation_unclear": d.user_pronunciation_unclear,
                        "per": d.per,
                        "feedback_messages": d.feedback_messages,
                    }
                    for d in diagnosed
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"wrote {args.out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
