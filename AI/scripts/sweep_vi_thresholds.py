"""Offline B-2 threshold sweep on the VI cohort.

Reads the cached ASR state produced by ``collect_vi_diagnoses.py`` and
re-runs :func:`bareun_scoring.diagnose_utterance` + ``build_feedback``
for every (min_posterior, max_gop_ratio_suppress, surface_policy)
combination. **No model forward passes**. All the cost has already
been paid by the B-3 collection pass.

Two metrics matter for the sweep:

  - ``avg_surfaced_per_utt`` — how many feedback messages a learner
    would see per utterance. Sweet spot is roughly ``0.5 < x < 2.5``
    on this VI corpus: below 0.5 is "no feedback even though we know
    these are L2 learners with errors", above 2.5 is "wall of red
    that overloads the user". The current production default sits
    near the middle of this band.
  - ``l1_signature_match_ratio`` — share of utterances where the L1
    matcher fired at least once. Recall of the matcher matters more
    than raw error count for the personalized-feedback story.

Both are computed against the **B-3 sampled** VI subset (no native
slice here — that's the WS6 golden manifest's job, not this one).

Usage::

    cd AI && VIRTUAL_ENV= uv run python scripts/sweep_vi_thresholds.py \
        --in-jsonl outputs/vi-matcher-recall-full/results_seed42_n200.jsonl \
        --out-md outputs/vi-threshold-sweep.md

Production thresholds (`AI/packages/scoring/`) are read-only here.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

REPO_AI = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_AI / "scripts"))


# ----- IO -------------------------------------------------------------------


def _load_jsonl(p: Path) -> list[dict]:
    rows = []
    with p.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


@dataclass(frozen=True)
class CachedASR:
    logits: np.ndarray
    emission_frames: list[int]
    phoneme_tokens: list[str]
    phoneme_posteriors: list[float]
    timestamps_start: np.ndarray
    timestamps_end: np.ndarray


def _load_cache(cache_dir: Path, utt_id: str) -> CachedASR:
    npz_path = cache_dir / f"{utt_id}.npz"
    data = np.load(npz_path, allow_pickle=False)
    return CachedASR(
        logits=data["logits"].astype(np.float32, copy=False),
        emission_frames=[int(x) for x in data["emission_frames"].tolist()],
        phoneme_tokens=[],  # filled from row["realized_phonemes"]
        phoneme_posteriors=[
            float(x) for x in data["phoneme_posteriors"].tolist()
        ],
        timestamps_start=data["timestamps_start"].astype(np.float32, copy=False),
        timestamps_end=data["timestamps_end"].astype(np.float32, copy=False),
    )


# ----- per-cell aggregation -------------------------------------------------


@dataclass
class CellMetrics:
    n: int = 0
    n_skipped: int = 0
    n_with_errors: int = 0
    n_with_l1_sig: int = 0
    n_with_surfaced: int = 0
    sum_errors: int = 0
    sum_surfaced: int = 0
    sum_l1_sig_errors: int = 0
    l1_sig_counts: Counter = None
    # Distribution buckets: "low" (≤0.3), "mid" (0.3-2.5], "high" (>2.5)
    n_low: int = 0
    n_mid: int = 0
    n_high: int = 0

    def __post_init__(self):
        if self.l1_sig_counts is None:
            self.l1_sig_counts = Counter()

    def add(self, *, skipped: bool, n_errors: int, n_surfaced: int,
            n_l1_sig_errors: int, l1_sigs_in_utt: list[str]) -> None:
        self.n += 1
        if skipped:
            self.n_skipped += 1
            return
        if n_errors > 0:
            self.n_with_errors += 1
        self.sum_errors += n_errors
        self.sum_surfaced += n_surfaced
        if n_surfaced > 0:
            self.n_with_surfaced += 1
        self.sum_l1_sig_errors += n_l1_sig_errors
        if l1_sigs_in_utt:
            self.n_with_l1_sig += 1
            for s in l1_sigs_in_utt:
                self.l1_sig_counts[s] += 1
        if n_surfaced <= 0.3:
            self.n_low += 1
        elif n_surfaced <= 2.5:
            self.n_mid += 1
        else:
            self.n_high += 1

    def as_dict(self) -> dict:
        n = max(1, self.n)
        n_eff = max(1, self.n - self.n_skipped)
        return {
            "n": self.n,
            "n_skipped": self.n_skipped,
            "skipped_rate": self.n_skipped / n,
            "avg_surfaced_per_utt": self.sum_surfaced / n,
            "avg_surfaced_per_kept_utt": self.sum_surfaced / n_eff,
            "n_with_surfaced": self.n_with_surfaced,
            "surfaced_rate": self.n_with_surfaced / n,
            "n_with_errors": self.n_with_errors,
            "error_rate": self.n_with_errors / n,
            "n_with_l1_sig": self.n_with_l1_sig,
            "l1_sig_rate": self.n_with_l1_sig / n,
            "avg_errors_per_kept_utt": self.sum_errors / n_eff,
            "l1_sig_per_error_ratio": (
                self.sum_l1_sig_errors / max(1, self.sum_errors)
            ),
            "n_low": self.n_low,
            "n_mid": self.n_mid,
            "n_high": self.n_high,
            "low_rate": self.n_low / n,
            "mid_rate": self.n_mid / n,
            "high_rate": self.n_high / n,
            "top_l1_sigs": self.l1_sig_counts.most_common(5),
        }


# ----- main -----------------------------------------------------------------


def _process(rows: list[dict], cache_dir: Path, grid_cells: list[dict]) -> dict:
    """Re-run diagnose_utterance for every (mp, gop, surface) cell."""
    from bareun_common.schemas import PhonemeTimestamp
    from bareun_common.taxonomy import L1
    from bareun_feedback import attach_l1_signatures, build_feedback
    from bareun_g2p import hangul_to_ksampa, to_g2p_result
    from bareun_scoring import diagnose_utterance

    # Pre-resolve cached ASR per row once.
    cached_by_id: dict[str, CachedASR] = {}
    canonical_by_id: dict[str, tuple] = {}
    for r in rows:
        utt_id = r["id"]
        c = _load_cache(cache_dir, utt_id)
        # Recover phoneme_tokens from row (we didn't save in npz to keep it numeric).
        c = CachedASR(
            logits=c.logits,
            emission_frames=c.emission_frames,
            phoneme_tokens=list(r["realized_phonemes"]),
            phoneme_posteriors=list(r["realized_posteriors"]),
            timestamps_start=c.timestamps_start,
            timestamps_end=c.timestamps_end,
        )
        cached_by_id[utt_id] = c
        g2p_out = to_g2p_result(r["prompt"])
        canonical_phonemes = hangul_to_ksampa(g2p_out.pronunciation)
        canonical_by_id[utt_id] = (
            canonical_phonemes,
            g2p_out.pronunciation,
            g2p_out.rule_traces,
        )

    # Build timestamp list per utterance once.
    timestamps_by_id: dict[str, list] = {}
    for utt_id, c in cached_by_id.items():
        timestamps_by_id[utt_id] = [
            PhonemeTimestamp(
                phoneme=tok,
                start=float(c.timestamps_start[i]),
                end=float(c.timestamps_end[i]),
            )
            for i, tok in enumerate(c.phoneme_tokens)
        ]

    # Per-cell results.
    cell_results: dict[tuple, CellMetrics] = {}
    # Sweep loop.
    n_cells = len(grid_cells)
    for ci, cell in enumerate(grid_cells, 1):
        cm = CellMetrics()
        mp = cell["min_posterior"]
        gop = cell["max_gop_ratio_suppress"]
        sp = cell["surface_policy"]
        # Use fixed utterance-level guards = currently-in-prod defaults.
        max_len_dev = cell.get("max_len_deviation", 1.0)
        max_err_rate = cell.get("max_error_rate", 0.70)
        # Per-utt loop.
        for r in rows:
            utt_id = r["id"]
            c = cached_by_id[utt_id]
            canonical_phonemes, canon_pronunciation, rule_traces = canonical_by_id[utt_id]
            ts = timestamps_by_id[utt_id]
            diag = diagnose_utterance(
                canonical_phonemes=canonical_phonemes,
                realized_phonemes=c.phoneme_tokens,
                realized_timestamps=ts,
                canonical_pronunciation=canon_pronunciation,
                rule_traces=rule_traces,
                realized_posteriors=c.phoneme_posteriors,
                logits=c.logits,
                emission_frames=c.emission_frames,
                vocab=r.get("_vocab") or _load_vocab_once(),
                min_posterior=mp,
                max_gop_ratio_suppress=gop,
                max_len_deviation=max_len_dev,
                max_error_rate=max_err_rate,
            )
            enriched = attach_l1_signatures(diag.errors, L1("VIETNAM"))
            feedback = build_feedback(
                errors=enriched, input_text=r["prompt"], surface_policy=sp
            )
            l1_sigs_in_utt = [
                e.tags.l1_signature.value
                for e in enriched
                if e.tags.l1_signature is not None
            ]
            n_l1_sig_errors = len(l1_sigs_in_utt)
            cm.add(
                skipped=bool(diag.skipped_reason),
                n_errors=len(diag.errors),
                n_surfaced=len(feedback.messages),
                n_l1_sig_errors=n_l1_sig_errors,
                l1_sigs_in_utt=l1_sigs_in_utt,
            )
        cell_results[(mp, gop, sp)] = cm
        print(f"  cell [{ci}/{n_cells}] mp={mp:.2f} gop={gop:.2f} sp={sp}: "
              f"avg_surf={cm.sum_surfaced/max(1,cm.n):.2f} "
              f"skip%={cm.n_skipped/max(1,cm.n)*100:.0f} "
              f"l1_sig%={cm.n_with_l1_sig/max(1,cm.n)*100:.0f}")
    return {f"{k[0]:.2f}|{k[1]:.2f}|{k[2]}": v.as_dict()
            for k, v in cell_results.items()}


_VOCAB_CACHE = None


def _load_vocab_once() -> dict:
    global _VOCAB_CACHE
    if _VOCAB_CACHE is None:
        path = (
            Path("/home/j-k14a302/S14P31A302/AI/data")
            / "dataset_build" / "artifacts" / "combined" / "vocab.json"
        )
        _VOCAB_CACHE = json.loads(path.read_text())
    return _VOCAB_CACHE


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-jsonl", type=Path, required=True)
    ap.add_argument(
        "--cache-dir", type=Path, default=None,
        help="defaults to <in-jsonl-parent>/cache",
    )
    ap.add_argument(
        "--out-json", type=Path,
        default=REPO_AI / "outputs" / "vi-matcher-recall-full" / "vi_sweep_results.json",
    )
    ap.add_argument("--min-posteriors", default="0.30,0.40,0.45,0.55")
    ap.add_argument("--gop-ratios", default="0.65,0.70,0.75,0.80,0.85")
    ap.add_argument("--surface-policies", default="l1_only,l1_plus_process,all")
    ap.add_argument("--quick", action="store_true",
                    help="Use a reduced 3x2x2 grid for fast iteration")
    args = ap.parse_args()

    rows = _load_jsonl(args.in_jsonl)
    cache_dir = args.cache_dir or args.in_jsonl.parent / "cache"
    print(f"loaded {len(rows)} rows from {args.in_jsonl}")
    print(f"cache_dir: {cache_dir}")

    if args.quick:
        mps = [0.40, 0.55]
        gops = [0.70, 0.80]
        sps = ["l1_only", "l1_plus_process"]
    else:
        mps = [float(x) for x in args.min_posteriors.split(",")]
        gops = [float(x) for x in args.gop_ratios.split(",")]
        sps = [s.strip() for s in args.surface_policies.split(",")]

    grid_cells = []
    for mp in mps:
        for gop in gops:
            for sp in sps:
                grid_cells.append({
                    "min_posterior": mp,
                    "max_gop_ratio_suppress": gop,
                    "surface_policy": sp,
                })
    print(f"grid: {len(grid_cells)} cells × {len(rows)} rows = "
          f"{len(grid_cells) * len(rows)} diagnose_utterance calls")

    t0 = time.time()
    cell_grid = _process(rows, cache_dir, grid_cells)
    print(f"sweep done in {time.time() - t0:.1f}s")

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(
        json.dumps(
            {
                "in_jsonl": str(args.in_jsonl),
                "n_rows": len(rows),
                "grid": {
                    "min_posteriors": mps,
                    "max_gop_ratio_suppress": gops,
                    "surface_policies": sps,
                },
                "cells": cell_grid,
                "fixed": {"max_len_deviation": 1.0, "max_error_rate": 0.70},
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"wrote {args.out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
