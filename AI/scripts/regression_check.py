"""Lightweight regression gate for the WS6 golden manifest.

Designed to be the per-PR canary: builds (or reuses) the wav2vec
logits cache for a 20-utterance subset, runs G2P + diagnose + feedback
at the WS-recommended thresholds, and exits non-zero if any *active*
metric gate fails. Inactive gates are still printed for visibility.

The gate values are picked to match the WS1 / WS3 acceptance criteria
from the recovery plan. Each gate has an ``active`` flag:

  - ``record_only`` (default at WS6 merge time) — print the metric
    but never fail; this is the snapshot WS1/WS3 will baseline against.
  - ``active`` (post-WS1/WS3 merge) — fail the build when the metric
    regresses below the threshold.

Toggling a gate from record-only to active is a single-line edit at
the bottom of this file once the matching workstream merges.

Usage::

    cd AI && VIRTUAL_ENV= uv run python scripts/regression_check.py

    # CPU-only (slower; CI on agents without CUDA):
    cd AI && VIRTUAL_ENV= uv run python scripts/regression_check.py --device cpu

    # Custom thresholds (e.g. tighten before promoting a gate to active):
    cd AI && VIRTUAL_ENV= uv run python scripts/regression_check.py \\
        --min-l2-surfaced 1.5 --max-empty-feedback 0.05

Exit codes
----------
0  all active gates passed
1  one or more active gates failed
2  setup error (missing manifest, checkpoint, cache, etc.)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

from eval_golden import (  # noqa: E402
    DEFAULT_VOCAB,
    GOLDEN_DIR,
    GOLDEN_MANIFEST,
    aggregate,
    build_or_load_cache,
    diagnose_one_cached,
    load_manifest,
    resolve_default_checkpoint,
)

# Default subset size for the per-PR canary. 5 utterances × 4 slices
# (native + ZH/JA/VI) gives the strongest signal in the shortest time.
DEFAULT_SUBSET_PER_SLICE = 5


@dataclass
class GateResult:
    name: str
    value: float
    threshold: float
    comparator: str  # "<=" or ">="
    active: bool
    passed: bool

    def pretty(self) -> str:
        status = "PASS" if self.passed else ("FAIL" if self.active else "RECORD")
        return (
            f"  [{status}] {self.name}: {self.value:.3f} {self.comparator} "
            f"{self.threshold:.3f}  ({'active' if self.active else 'record-only'})"
        )


def _slice_subset(rows: list[dict], per_slice: int) -> list[dict]:
    """Take the first `per_slice` rows from each learner_profile.

    Manifest order is deterministic (seeded build), so the same rows
    end up in the canary every PR.
    """
    out: list[dict] = []
    seen: dict[str, int] = {}
    for r in rows:
        p = r.get("learner_profile", "native")
        seen.setdefault(p, 0)
        if seen[p] >= per_slice:
            continue
        seen[p] += 1
        out.append(r)
    return out


def _evaluate_gates(
    metrics: dict[str, dict[str, float]],
    *,
    min_l2_surfaced: float,
    max_empty_feedback: float,
    min_l1_match: float,
    max_native_surfaced: float,
    active_l2_surfaced: bool,
    active_empty_feedback: bool,
    active_native_surfaced: bool,
    active_l1_match: bool,
) -> list[GateResult]:
    l2_keys = [k for k in metrics if k.startswith("L2:")]
    n_l2 = max(1, len(l2_keys))
    l2_avg_surfaced = (
        sum(metrics[k].get("avg_surfaced_per_utt", 0) for k in l2_keys) / n_l2
    )
    # empty_feedback_rate: take the WORST L2 slice so an outlier L1 isn't
    # masked by the rest.
    empty_feedback_worst_l2 = (
        max((metrics[k].get("empty_feedback_rate", 1.0) for k in l2_keys), default=1.0)
    )
    l1_match_avg = (
        sum(metrics[k].get("l1_match_rate", 0) for k in l2_keys) / n_l2
    )
    native = metrics.get("native", {})
    native_surfaced = native.get("avg_surfaced_per_utt", 0)

    gates: list[GateResult] = []
    gates.append(
        GateResult(
            name="L2 avg surfaced messages/utterance",
            value=l2_avg_surfaced,
            threshold=min_l2_surfaced,
            comparator=">=",
            active=active_l2_surfaced,
            passed=l2_avg_surfaced >= min_l2_surfaced,
        )
    )
    gates.append(
        GateResult(
            name="L2 (worst slice) empty_feedback_rate",
            value=empty_feedback_worst_l2,
            threshold=max_empty_feedback,
            comparator="<=",
            active=active_empty_feedback,
            passed=empty_feedback_worst_l2 <= max_empty_feedback,
        )
    )
    gates.append(
        GateResult(
            name="L2 L1-signature match rate",
            value=l1_match_avg,
            threshold=min_l1_match,
            comparator=">=",
            active=active_l1_match,
            passed=l1_match_avg >= min_l1_match,
        )
    )
    gates.append(
        GateResult(
            name="Native avg surfaced/utterance (FP budget)",
            value=native_surfaced,
            threshold=max_native_surfaced,
            comparator="<=",
            active=active_native_surfaced,
            passed=native_surfaced <= max_native_surfaced,
        )
    )
    return gates


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=GOLDEN_MANIFEST)
    ap.add_argument("--checkpoint", type=Path, default=None)
    ap.add_argument("--vocab", type=Path, default=DEFAULT_VOCAB)
    ap.add_argument("--device", default=None)
    ap.add_argument(
        "--per-slice",
        type=int,
        default=DEFAULT_SUBSET_PER_SLICE,
        help="N utterances per learner_profile (subset size for the canary)",
    )
    ap.add_argument(
        "--min-posterior",
        type=float,
        default=0.40,
        help="WS1's recommended diagnosis posterior threshold (see "
        "threshold-sweep-report.md)",
    )
    ap.add_argument(
        "--surface-policy",
        choices=["l1_only", "l1_plus_process", "all"],
        default="l1_plus_process",
    )

    # Acceptance-gate thresholds. Defaults come from the recovery plan;
    # the --active-* flags decide whether a failure is fatal.
    ap.add_argument("--min-l2-surfaced", type=float, default=1.0)
    ap.add_argument("--max-empty-feedback", type=float, default=0.30)
    ap.add_argument("--min-l1-match", type=float, default=0.10)
    ap.add_argument("--max-native-surfaced", type=float, default=0.50)

    # By default WS6 ships in record-only mode. Each WS that owns a
    # metric flips its flag to --active-... when it merges.
    ap.add_argument("--active-l2-surfaced", action="store_true")
    ap.add_argument("--active-empty-feedback", action="store_true")
    ap.add_argument("--active-l1-match", action="store_true")
    ap.add_argument("--active-native-surfaced", action="store_true")
    # Convenience: turn ALL gates on (post-merge regression mode).
    ap.add_argument("--enforce", action="store_true")

    ap.add_argument(
        "--out-json",
        type=Path,
        default=GOLDEN_DIR / "regression_canary.json",
    )
    args = ap.parse_args()

    if not args.manifest.exists():
        print(f"[setup] missing manifest: {args.manifest}", file=sys.stderr)
        return 2

    try:
        checkpoint = args.checkpoint or resolve_default_checkpoint()
    except SystemExit as e:
        print(f"[setup] {e}", file=sys.stderr)
        return 2
    rows = load_manifest(args.manifest)
    subset = _slice_subset(rows, args.per_slice)
    print(f"canary subset: {len(subset)} utterances ({args.per_slice} per slice)")

    from bareun_asr import PhonemeRecognizer

    device = args.device
    if device is None:
        try:
            import torch

            device = "cuda:0" if torch.cuda.is_available() else "cpu"
        except Exception:
            device = "cpu"

    t0 = time.time()
    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=checkpoint, vocab_path=args.vocab, device=device
    )
    print(f"recognizer ready on {device} ({time.time() - t0:.1f}s)")

    t0 = time.time()
    cache, timing = build_or_load_cache(subset, recognizer=rec)
    print(
        f"cache: {int(timing['hits'])} hits / {int(timing['misses'])} misses "
        f"({time.time() - t0:.1f}s wall)"
    )

    t0 = time.time()
    diagnosed = []
    for r in subset:
        cached = cache.get(r["id"])
        if cached is None:
            continue
        diagnosed.append(
            diagnose_one_cached(
                r,
                cached,
                vocab=rec.vocab,
                min_posterior=args.min_posterior,
                surface_policy=args.surface_policy,
            )
        )
    diag_elapsed = time.time() - t0
    metrics = aggregate(diagnosed)
    print(f"diagnose: {len(diagnosed)} utts in {diag_elapsed:.1f}s")
    print()

    gates = _evaluate_gates(
        metrics,
        min_l2_surfaced=args.min_l2_surfaced,
        max_empty_feedback=args.max_empty_feedback,
        min_l1_match=args.min_l1_match,
        max_native_surfaced=args.max_native_surfaced,
        active_l2_surfaced=args.active_l2_surfaced or args.enforce,
        active_empty_feedback=args.active_empty_feedback or args.enforce,
        active_l1_match=args.active_l1_match or args.enforce,
        active_native_surfaced=args.active_native_surfaced or args.enforce,
    )

    print("Gate results:")
    for g in gates:
        print(g.pretty())

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(
        json.dumps(
            {
                "config": {
                    "min_posterior": args.min_posterior,
                    "surface_policy": args.surface_policy,
                    "per_slice": args.per_slice,
                    "n_utterances": len(diagnosed),
                },
                "metrics": metrics,
                "gates": [
                    {
                        "name": g.name,
                        "value": g.value,
                        "threshold": g.threshold,
                        "comparator": g.comparator,
                        "active": g.active,
                        "passed": g.passed,
                    }
                    for g in gates
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"\nwrote {args.out_json}")

    failures = [g for g in gates if g.active and not g.passed]
    if failures:
        print(f"\nFAILED {len(failures)} active gate(s):")
        for g in failures:
            print(f"  - {g.name}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
