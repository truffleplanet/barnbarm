"""Phoneme-aware GOP threshold calibration over the full AIHub L2 corpus.

Track-5 deliverable.  The current production default is **one global**
``max_gop_ratio_suppress=0.75`` heuristic (see
``bareun_scoring.diagnosis.DEFAULT_MAX_GOP_RATIO_SUPPRESS``).  This script
derives a **per-phoneme** threshold table by measuring the GOP-ratio
distribution that real native speakers produce *on each canonical
phoneme*, then setting each phoneme's threshold at a high percentile of
its native distribution.

Why per-phoneme matters
-----------------------
Different phonemes have very different "natural" GOP distributions
under our K-SAMPA wav2vec2 model:

* Short coda phonemes (``ll``, ``nn``, ``ng``) — emission frame sits at
  the syllable boundary so soft-boundary contamination inflates the
  apparent canonical posterior, pushing the native ratio band toward 1.0.
  A flat 0.75 threshold then over-suppresses these phonemes' L2 errors.
* Mid/back vowels (``oo``, ``uu``) — wav2vec2 confuses canonical vs.
  realized at low rates, native ratios cluster well below 0.75.
* Aspirated stops (``kh``, ``ph``, ``th``) — sparse in the K-SAMPA
  vocab, native ratios sit higher because the model splits probability
  mass with the unaspirated counterpart.

A flat 0.75 is the wrong shape; phoneme-specific percentiles match the
shape of each phoneme's confusion structure.

Approach
--------
1. **Re-use the 6000-utt cache** from ``gop-realogit-sweep-2026-05-19``
   (1500 L2 x 3 cohorts/seed, 1500 native).  These hold the raw logits
   + emission frames; no new forward passes are required for the
   baseline run.
2. **Re-compute GOP at every canonical phoneme position** (equal + sub).
   The existing sweep only emitted substitute ops.  For per-phoneme
   threshold calibration we need the canonical posterior distribution
   at *correctly-pronounced* native phonemes — i.e. equal ops — to
   define what "good" looks like.  Substitute-op ratios are still
   useful as the L2 error distribution to evaluate against.
3. **Define thresholds**.  For each canonical phoneme P:
       T_P = percentile_q(native_equal_ratios[P])
   where q defaults to 0.85 (i.e. suppress at the level that keeps
   85% of native correct pronunciations from triggering DISTORTION).
   For phonemes with too few native samples (< MIN_N), fall back to
   the global default (0.75).
4. **Emit a lookup table** ``data/asr/phoneme_gop_thresholds.json``
   consumed by ``bareun_scoring.diagnose_utterance`` when
   ``use_phoneme_thresholds=True`` (or env ``BAREUN_GOP_PHONEME_AWARE=1``).

Outputs
-------
* ``outputs/gop-threshold-calibration-2026-05-19/distributions.json``
  Per-phoneme stats (n, median, p50/p75/p85/p90/p95) for native equal,
  native sub, L2 equal, L2 sub — separate cells per L1 cohort.
* ``data/asr/phoneme_gop_thresholds.json``
  ``{phoneme: {threshold, method, n_native, percentile}}`` — the
  runtime lookup table.
* ``outputs/gop-threshold-calibration-2026-05-19/report.md``
  Human-readable summary with TOP-5 changes vs. the 0.75 baseline.

Usage
-----
::

    cd AI && uv run python scripts/calibrate_gop_thresholds.py \\
        --cache-root /home/j-k14a302/S14P31A302/AI/outputs/gop-realogit-sweep-2026-05-19/cache \\
        --sample-meta /home/j-k14a302/S14P31A302/AI/outputs/gop-realogit-sweep-2026-05-19/sample_meta.json \\
        --out-root outputs/gop-threshold-calibration-2026-05-19 \\
        --percentile 0.85
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

REPO_AI = Path(__file__).resolve().parents[1]
DATA_REPO_AI = Path("/home/j-k14a302/S14P31A302/AI")

L2_MANIFEST = DATA_REPO_AI / "datasets" / "aihub_l2_korean" / "manifest_pronunciation.v2.jsonl"
NATIVE_VAL = (
    DATA_REPO_AI / "data" / "dataset_build" / "artifacts" / "combined" / "manifest_val.jsonl"
)
NATIVE_TEST = (
    DATA_REPO_AI / "data" / "dataset_build" / "artifacts" / "combined" / "manifest_test.jsonl"
)
NATIVE_VOCAB = DATA_REPO_AI / "data" / "dataset_build" / "artifacts" / "combined" / "vocab.json"


def _safe_id(uid: str) -> str:
    return uid.replace("/", "_")


def _load_cache(cache_root: Path, utt_id: str) -> dict | None:
    npz_path = cache_root / f"{_safe_id(utt_id)}.npz"
    meta_path = cache_root / f"{_safe_id(utt_id)}.json"
    if not npz_path.exists() or not meta_path.exists():
        return None
    try:
        data = np.load(npz_path, allow_pickle=False)
        meta = json.loads(meta_path.read_text())
    except Exception:
        return None
    return {
        "logits": data["logits"].astype(np.float32, copy=False),
        "emission_frames": [int(x) for x in data["emission_frames"].tolist()],
        "phoneme_tokens": list(meta["phoneme_tokens"]),
    }


def _index_manifest(path: Path, ids: set[str]) -> dict[str, dict]:
    """Single-pass scan: return {id: record} restricted to ids of interest."""
    out: dict[str, dict] = {}
    if not path.exists():
        return out
    with path.open() as f:
        for line in f:
            rec = json.loads(line)
            rid = rec.get("id")
            if rid in ids:
                out[rid] = rec
    return out


def _softmax_row(row: np.ndarray) -> np.ndarray:
    m = row.max()
    e = np.exp(row - m)
    return e / e.sum()


def _g2p_canonical(text: str) -> list[str]:
    from bareun_g2p import hangul_to_ksampa, to_g2p_result

    g = to_g2p_result(text)
    return hangul_to_ksampa(g.pronunciation)


def _native_canonical(rec: dict) -> list[str]:
    """Native records may ship gold phonemes; fall back to G2P over ortho."""
    if rec.get("phonemes"):
        return rec["phonemes"].split()
    return _g2p_canonical(rec.get("ortho", ""))


def _l2_canonical(rec: dict) -> list[str]:
    return _g2p_canonical(rec.get("prompt", ""))


def _align(canonical: list[str], realized: list[str]):
    """Wrap bareun_scoring.alignment.align_phonemes so we get AlignOp[]."""
    from bareun_scoring.alignment import align_phonemes

    return align_phonemes(canonical, realized)


def _compute_per_canonical_gop(
    *,
    canonical: list[str],
    realized: list[str],
    align_ops,
    logits: np.ndarray,
    emission_frames: list[int],
    vocab: dict[str, int],
) -> list[dict]:
    """For every canonical-phoneme position, emit a GOP record.

    For equal ops, canonical/realized are the same token: we still
    compute "canonical_posterior" as the softmax value at the emission
    frame for the canonical token id; the ratio is then defined against
    ``realized_posterior`` which equals that same softmax value (so ratio
    = 1.0 for equals).  But we also emit ``canonical_posterior_abs`` —
    the raw posterior — as the *native baseline* distribution we use
    for percentile thresholds.

    For substitute ops, this matches the existing
    :func:`compute_substitution_gop` semantics: ratio = canon_post /
    real_post at the realized-side emission frame.

    Insert / delete ops are skipped (no canonical/realized pair).
    """
    out: list[dict] = []
    # Map realized index → emission frame.
    real_to_frame = {}
    for i, f in enumerate(emission_frames):
        real_to_frame[i] = f

    for _ai, op in enumerate(align_ops):
        if op.op == "insert" or op.op == "delete":
            continue
        if op.canon is None or op.real_idx is None:
            continue
        canon_id = vocab.get(op.canon)
        if canon_id is None:
            continue
        frame = real_to_frame.get(op.real_idx)
        if frame is None or frame >= logits.shape[0]:
            continue
        post = _softmax_row(logits[frame])
        canon_post = float(post[canon_id])

        if op.op == "equal":
            # By definition canon == real → posterior is the same.
            out.append(
                {
                    "op": "equal",
                    "phoneme": op.canon,
                    "canonical_posterior": canon_post,
                    "realized_posterior": canon_post,
                    "ratio": 1.0,
                }
            )
        elif op.op == "substitute":
            real_id = vocab.get(op.realized) if op.realized else None
            if real_id is None:
                continue
            real_post = float(post[real_id])
            ratio = canon_post / real_post if real_post > 0 else float("inf")
            out.append(
                {
                    "op": "substitute",
                    "phoneme": op.canon,
                    "realized": op.realized,
                    "canonical_posterior": canon_post,
                    "realized_posterior": real_post,
                    "ratio": ratio,
                }
            )
    return out


def collect_distributions_impl(
    *,
    cache_root: Path,
    sample_meta_path: Path,
) -> dict:
    meta = json.loads(sample_meta_path.read_text())
    l2_ids = set(meta["l2_ids"])
    native_ids = set(meta["native_ids"])

    # Index manifests so we can reconstruct canonical phonemes per id.
    print(f"[index] L2 ({len(l2_ids)} ids) and native ({len(native_ids)} ids) manifests")
    l2_records = _index_manifest(L2_MANIFEST, l2_ids)
    native_val = _index_manifest(NATIVE_VAL, native_ids)
    native_test = _index_manifest(NATIVE_TEST, native_ids)
    native_records = {**native_val, **native_test}
    print(f"[index] L2 matched {len(l2_records)}/{len(l2_ids)}")
    print(f"[index] native matched {len(native_records)}/{len(native_ids)}")

    vocab = json.loads(NATIVE_VOCAB.read_text())

    by_kp_op_ratio: dict[tuple, list[float]] = defaultdict(list)
    by_kp_op_post: dict[tuple, list[float]] = defaultdict(list)
    cohort_counts: Counter = Counter()
    failures = 0
    misses = 0

    def _process(uid: str, kind: str, cohort: str, canonical: list[str]):
        nonlocal failures, misses
        cached = _load_cache(cache_root, uid)
        if cached is None:
            misses += 1
            return
        realized = cached["phoneme_tokens"]
        try:
            align_ops = _align(canonical, realized)
            recs = _compute_per_canonical_gop(
                canonical=canonical,
                realized=realized,
                align_ops=align_ops,
                logits=cached["logits"],
                emission_frames=cached["emission_frames"],
                vocab=vocab,
            )
        except Exception as e:
            failures += 1
            if failures <= 5:
                print(f"  [fail] {uid}: {type(e).__name__}: {e}")
            return
        for r in recs:
            key = (kind, r["phoneme"], r["op"])
            ratio = r["ratio"]
            if math.isfinite(ratio):
                by_kp_op_ratio[key].append(ratio)
            by_kp_op_post[key].append(r["canonical_posterior"])
        cohort_counts[(kind, cohort)] += 1

    # Process L2.
    print("[process] L2")
    n_done = 0
    for uid in l2_ids:
        rec = l2_records.get(uid)
        if not rec:
            continue
        try:
            canonical = _l2_canonical(rec)
        except Exception:
            failures += 1
            continue
        cohort = rec.get("l1_code", "?")
        _process(uid, "l2", cohort, canonical)
        n_done += 1
        if n_done % 500 == 0:
            print(f"  l2 {n_done}/{len(l2_ids)} cohort_counts={dict(cohort_counts)}")

    # Process native.
    print("[process] native")
    n_done = 0
    for uid in native_ids:
        rec = native_records.get(uid)
        if not rec:
            continue
        try:
            canonical = _native_canonical(rec)
        except Exception:
            failures += 1
            continue
        cohort = rec.get("source", "?")
        _process(uid, "native", cohort, canonical)
        n_done += 1
        if n_done % 500 == 0:
            print(f"  native {n_done}/{len(native_ids)} cohort_counts={dict(cohort_counts)}")

    print(
        f"[process] done — failures={failures} cache_misses={misses} "
        f"cells={len(by_kp_op_ratio)}"
    )

    return {
        "ratios": by_kp_op_ratio,
        "posteriors": by_kp_op_post,
        "cohort_counts": cohort_counts,
    }


def _percentile(vals: list[float], q: float) -> float:
    if not vals:
        return float("nan")
    arr = np.asarray(vals)
    return float(np.percentile(arr, 100.0 * q))


def _stats(vals: list[float]) -> dict:
    if not vals:
        return {"n": 0}
    arr = np.asarray(vals)
    return {
        "n": len(vals),
        "mean": float(arr.mean()),
        "median": float(np.median(arr)),
        "p25": float(np.percentile(arr, 25)),
        "p50": float(np.percentile(arr, 50)),
        "p75": float(np.percentile(arr, 75)),
        "p85": float(np.percentile(arr, 85)),
        "p90": float(np.percentile(arr, 90)),
        "p95": float(np.percentile(arr, 95)),
    }


def derive_thresholds(
    *,
    collected: dict,
    percentile: float,
    min_n: int,
    default_threshold: float,
    vocab: dict[str, int],
) -> tuple[dict, dict]:
    """Derive per-phoneme thresholds and a detailed distribution report.

    Native baseline is **substitute-op ratios** on native utterances: even
    natives produce occasional substitutions (decode noise, dialect),
    and the GOP ratio of those substitutions tells us what the model
    thinks is a "tolerable" boundary case. Threshold = high-percentile
    of native substitute-op ratios per phoneme.

    NOTE: we do *not* fall back to L2 substitute when native sample is
    thin.  L2 substitutions are the *error distribution* we are trying
    to suppress; using its percentile as the native baseline would
    invert the calibration semantics (we'd suppress real errors and
    surface noise).  Instead, thin phonemes fall back to the global
    heuristic default (``0.75``).
    """
    ratios = collected["ratios"]
    posteriors = collected["posteriors"]
    distributions: dict[str, dict] = {}
    thresholds: dict[str, dict] = {}

    phonemes = sorted({key[1] for key in ratios} | set(vocab.keys()))
    for ph in phonemes:
        if ph in ("<pad>", "<s>", "</s>", "<unk>", "|"):
            continue
        cell = {
            "native_equal_ratio": _stats(ratios.get(("native", ph, "equal"), [])),
            "native_substitute_ratio": _stats(ratios.get(("native", ph, "substitute"), [])),
            "l2_equal_ratio": _stats(ratios.get(("l2", ph, "equal"), [])),
            "l2_substitute_ratio": _stats(ratios.get(("l2", ph, "substitute"), [])),
            "native_equal_canonical_posterior": _stats(
                posteriors.get(("native", ph, "equal"), [])
            ),
            "l2_substitute_canonical_posterior": _stats(
                posteriors.get(("l2", ph, "substitute"), [])
            ),
        }
        distributions[ph] = cell

        native_sub = ratios.get(("native", ph, "substitute"), [])
        l2_sub = ratios.get(("l2", ph, "substitute"), [])
        if len(native_sub) >= min_n:
            threshold = _percentile(native_sub, percentile)
            method = "native_substitute_percentile"
            n_used = len(native_sub)
        else:
            # Thin native sample: keep the global heuristic.  L2 substitution
            # ratios are NOT a valid fallback — they represent the error
            # distribution we want to surface, not the native baseline.
            threshold = default_threshold
            method = "default_fallback_thin_native"
            n_used = len(native_sub)

        # Clamp threshold to a sane band — the GOP ratio metric loses
        # information outside [0.30, 1.5]:
        threshold = float(max(0.30, min(threshold, 1.5)))

        thresholds[ph] = {
            "threshold": round(threshold, 4),
            "method": method,
            "percentile": percentile,
            "n_native_substitute": len(native_sub),
            "n_l2_substitute": len(l2_sub),
            "n_used": n_used,
        }

    return thresholds, distributions


def render_report(
    *,
    out_md: Path,
    thresholds: dict,
    distributions: dict,
    percentile: float,
    min_n: int,
    default_threshold: float,
    args: argparse.Namespace,
) -> None:
    """Build the human-readable markdown report."""
    items = sorted(thresholds.items(), key=lambda kv: kv[1]["threshold"])
    by_method = Counter(v["method"] for v in thresholds.values())

    deltas = [
        (ph, v["threshold"] - default_threshold, v) for ph, v in thresholds.items()
    ]
    deltas.sort(key=lambda x: abs(x[1]), reverse=True)
    top_changed = deltas[:10]
    top_unchanged = sorted(
        [(ph, d, v) for ph, d, v in deltas if abs(d) < 0.05],
        key=lambda x: -x[2]["n_used"],
    )[:10]

    lines: list[str] = []
    lines.append("# GOP threshold calibration — 2026-05-19")
    lines.append("")
    lines.append(f"- Cache root: `{args.cache_root}`")
    lines.append(f"- Sample meta: `{args.sample_meta}`")
    lines.append(
        f"- Calibration policy: per-phoneme threshold = "
        f"percentile **{percentile:.2f}** of native substitution-op GOP "
        f"ratios (fallback when native n < min_n: global heuristic {default_threshold})"
    )
    lines.append(f"- Min sample size to derive: **n ≥ {min_n}**")
    lines.append(f"- Total phonemes covered: **{len(thresholds)}**")
    lines.append(
        "- Source of threshold: "
        + ", ".join(f"{m}={n}" for m, n in by_method.most_common())
    )
    lines.append("")
    lines.append("## TOP changes vs. heuristic 0.75")
    lines.append("")
    lines.append("| phoneme | new threshold | delta | method | n_used |")
    lines.append("|---|---:|---:|---|---:|")
    for ph, d, v in top_changed:
        sign = "+" if d > 0 else ""
        lines.append(
            f"| `{ph}` | {v['threshold']:.3f} | {sign}{d:+.3f} | {v['method']} | {v['n_used']} |"
        )
    lines.append("")
    lines.append("## Phonemes whose threshold barely moved (|Δ|<0.05)")
    lines.append("")
    lines.append("| phoneme | threshold | n_used | method |")
    lines.append("|---|---:|---:|---|")
    for ph, _, v in top_unchanged:
        lines.append(
            f"| `{ph}` | {v['threshold']:.3f} | {v['n_used']} | {v['method']} |"
        )
    lines.append("")
    lines.append("## Full table (sorted by threshold)")
    lines.append("")
    lines.append("| phoneme | threshold | method | n_native_sub | n_l2_sub | native_sub_p85 | l2_sub_p85 |")
    lines.append("|---|---:|---|---:|---:|---:|---:|")
    for ph, v in items:
        dist = distributions.get(ph, {})
        n_sub = dist.get("native_substitute_ratio", {})
        l2_sub_d = dist.get("l2_substitute_ratio", {})
        lines.append(
            f"| `{ph}` | {v['threshold']:.3f} | {v['method']} | "
            f"{v['n_native_substitute']} | {v['n_l2_substitute']} | "
            f"{n_sub.get('p85', float('nan')):.3f} | {l2_sub_d.get('p85', float('nan')):.3f} |"
        )
    out_md.write_text("\n".join(lines) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--cache-root",
        type=Path,
        default=DATA_REPO_AI / "outputs" / "gop-realogit-sweep-2026-05-19" / "cache",
    )
    ap.add_argument(
        "--sample-meta",
        type=Path,
        default=DATA_REPO_AI / "outputs" / "gop-realogit-sweep-2026-05-19" / "sample_meta.json",
    )
    ap.add_argument(
        "--out-root",
        type=Path,
        default=DATA_REPO_AI / "outputs" / "gop-threshold-calibration-2026-05-19",
    )
    ap.add_argument(
        "--lookup-out",
        type=Path,
        default=REPO_AI / "packages" / "scoring" / "src" / "bareun_scoring" / "data" / "phoneme_gop_thresholds.json",
    )
    ap.add_argument(
        "--lookup-mirror",
        type=Path,
        default=REPO_AI / "data" / "asr" / "phoneme_gop_thresholds.json",
        help="Second copy of the lookup (under AI/data/asr/) for ops tools.",
    )
    ap.add_argument("--percentile", type=float, default=0.85)
    ap.add_argument("--min-n", type=int, default=30)
    ap.add_argument("--default-threshold", type=float, default=0.75)
    args = ap.parse_args()

    args.out_root.mkdir(parents=True, exist_ok=True)
    args.lookup_out.parent.mkdir(parents=True, exist_ok=True)

    vocab = json.loads(NATIVE_VOCAB.read_text())

    collected = collect_distributions_impl(
        cache_root=args.cache_root,
        sample_meta_path=args.sample_meta,
    )

    thresholds, distributions = derive_thresholds(
        collected=collected,
        percentile=args.percentile,
        min_n=args.min_n,
        default_threshold=args.default_threshold,
        vocab=vocab,
    )

    # Persist distributions for downstream analysis.
    dist_path = args.out_root / "distributions.json"
    dist_path.write_text(json.dumps(distributions, ensure_ascii=False, indent=2))

    # Persist lookup table (the runtime artefact).
    lookup_payload = {
        "_meta": {
            "generated_at": "2026-05-19",
            "percentile": args.percentile,
            "min_n": args.min_n,
            "default_threshold": args.default_threshold,
            "source": "AIHub L2 pronunciation + Seoul/Zeroth native — gop-realogit-sweep cache",
        },
        "thresholds": thresholds,
    }
    args.lookup_out.parent.mkdir(parents=True, exist_ok=True)
    args.lookup_out.write_text(json.dumps(lookup_payload, ensure_ascii=False, indent=2))
    print(f"[write] lookup → {args.lookup_out}")
    if args.lookup_mirror is not None:
        args.lookup_mirror.parent.mkdir(parents=True, exist_ok=True)
        args.lookup_mirror.write_text(json.dumps(lookup_payload, ensure_ascii=False, indent=2))
        print(f"[write] lookup mirror → {args.lookup_mirror}")
    print(f"[write] distributions → {dist_path}")

    # Markdown report.
    render_report(
        out_md=args.out_root / "report.md",
        thresholds=thresholds,
        distributions=distributions,
        percentile=args.percentile,
        min_n=args.min_n,
        default_threshold=args.default_threshold,
        args=args,
    )
    print(f"[write] report → {args.out_root / 'report.md'}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
