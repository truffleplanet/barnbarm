"""Daily 3-metric frame measurement for production regression detection.

Implements Option B (daily cron job) from the monitoring design:
- Runs against the golden manifest + optionally sampled production utterances
- Measures: native_surface_rate / L2_recall / L2_silence_rate
- Outputs Prometheus pushgateway-compatible text format OR JSON
- Designed to run without GPU when the ASR cache is warm

## 3-Metric Frame (from AI/docs/gop-realogit-sweep-2026-05-19.md)

| metric | definition | healthy direction |
|---|---|---|
| native_surface_rate | avg FeedbackMessages / native utt | low (policy-dependent; <0.5 at surface_policy=l1_only) |
| L2_recall | fraction of L2 utts with ≥1 surfaced message | high (>0.65 at surface_policy=all) |
| L2_silence_rate | fraction of L2 utts with 0 surfaced messages | low (<0.35 at surface_policy=all) |

Alert thresholds defined in AI/docs/monitoring-3metric-policy.md.

## Usage

    # Smoke run (no GPU, uses cached ASR):
    cd AI && uv run python scripts/monitoring_3metric_daily.py \\
        --golden-manifest data/golden/manifest.jsonl \\
        --vocab data/dataset_build/artifacts/combined/vocab.json \\
        --surface-policy all \\
        --min-posterior 0.20 \\
        --out-json /tmp/3metric_$(date +%F).json \\
        --out-prom /tmp/3metric_$(date +%F).prom \\
        --dry-run          # skip GPU; use cached only; skip prod sampling

    # Full daily run (with GPU, pushes to pushgateway):
    cd AI && CUDA_VISIBLE_DEVICES=3 \\
        uv run python scripts/monitoring_3metric_daily.py \\
            --golden-manifest data/golden/manifest.jsonl \\
            --vocab data/dataset_build/artifacts/combined/vocab.json \\
            --checkpoint /path/to/checkpoint \\
            --prod-manifest /mnt/prod-logs/utterances_last7d.jsonl \\
            --prod-sample-n 200 \\
            --pushgateway-url http://pushgateway:9091 \\
            --job-label bareun_3metric_daily

"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Repo paths
# ---------------------------------------------------------------------------

REPO_AI = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class MetricSummary:
    """Output container for a single cohort/slice."""

    slice_name: str  # e.g. "native", "L2:ZH", "L2:ALL", "overall"
    n_utts: int

    # Core 3-metric frame
    native_surface_rate: float  # avg messages per utt (only for native slices)
    L2_recall: float            # fraction of L2 utts with >=1 message
    L2_silence_rate: float      # fraction of L2 utts with 0 messages

    # Diagnostic auxiliaries
    avg_per: float              # average phoneme error rate
    skipped_rate: float         # fraction of utts skipped (too noisy)
    empty_feedback_rate: float  # fraction of utts with empty feedback

    # Classification sub-breakdown (native only; NaN for L2)
    native_std_violation_rate: float = float("nan")
    native_nonstandard_variation_rate: float = float("nan")
    native_system_error_rate: float = float("nan")


@dataclass
class DailyReport:
    run_date: str
    surface_policy: str
    min_posterior: float
    n_golden: int
    n_prod_sampled: int
    slices: list[MetricSummary]
    wall_seconds: float
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Classification helpers (reuse classify_native_surfaced logic inline)
# ---------------------------------------------------------------------------

CODA_NEUTRAL = {
    "k0": "kf", "kf": "kf", "kh": "kf", "kk": "kf",
    "p0": "pf", "pf": "pf", "ph": "pf", "pp": "pf",
    "t0": "tf", "tf": "tf", "th": "tf", "tt": "tf",
    "s0": "tf", "ss": "tf", "c0": "tf", "ch": "tf", "cc": "tf", "h0": "tf",
}

VOWEL_VARIATION = {
    frozenset({"ee", "ei"}), frozenset({"ye", "ee"}), frozenset({"we", "ee"}),
    frozenset({"wa", "aa"}), frozenset({"ya", "aa"}), frozenset({"yu", "uu"}),
    frozenset({"yo", "oo"}), frozenset({"yv", "vv"}), frozenset({"wv", "vv"}),
    frozenset({"oe", "ee"}), frozenset({"oe", "wi"}), frozenset({"xi", "ii"}),
    frozenset({"xx", "vv"}),
}

SONORANT_VARIATION = {frozenset({"ll", "nn"}), frozenset({"ll", "rr"})}

LARYNGEAL_VARIATION = {
    frozenset({"k0", "kk"}), frozenset({"k0", "kh"}),
    frozenset({"t0", "tt"}), frozenset({"t0", "th"}),
    frozenset({"p0", "pp"}), frozenset({"p0", "ph"}),
    frozenset({"s0", "ss"}), frozenset({"c0", "cc"}), frozenset({"c0", "ch"}),
}


def _classify_substitution(canon: Optional[str], realized: Optional[str], per: float) -> str:
    """Classify a single substitution into standard_violation / nonstandard_variation / system_error."""
    if canon is None or realized is None:
        return "system_error"
    if canon == realized:
        return "system_error"
    if per >= 0.40:
        return "system_error"
    if (
        canon in CODA_NEUTRAL
        and realized in CODA_NEUTRAL
        and CODA_NEUTRAL[canon] == CODA_NEUTRAL[realized]
    ):
        return "nonstandard_variation"
    pair = frozenset({canon, realized})
    if pair in VOWEL_VARIATION or pair in SONORANT_VARIATION or pair in LARYNGEAL_VARIATION:
        return "nonstandard_variation"
    return "standard_violation"


def _classify_feedback_messages(feedback_messages: list[dict], per: float) -> Counter:
    """Return per-message bucket counts for a single utterance."""
    counts: Counter = Counter()
    for msg in feedback_messages:
        canon = msg.get("canonical")
        realized = msg.get("realized")
        bucket = _classify_substitution(canon, realized, per)
        counts[bucket] += 1
    return counts


# ---------------------------------------------------------------------------
# Levenshtein (PER)
# ---------------------------------------------------------------------------


def _levenshtein(a: list[str], b: list[str]) -> int:
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ai in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, bj in enumerate(b, 1):
            cost = 0 if ai == bj else 1
            cur[j] = min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
        prev = cur
    return prev[-1]


# ---------------------------------------------------------------------------
# Diagnosis (no-GPU path — cache warm; GPU path — rebuild)
# ---------------------------------------------------------------------------


def _run_diagnosis(
    rows: list[dict],
    *,
    vocab: dict,
    min_posterior: float,
    surface_policy: str,
    recognizer=None,
    cache_dir: Optional[Path] = None,
    rebuild_cache: bool = False,
) -> list[dict]:
    """Run G2P + diagnose + feedback on rows. Returns list of result dicts.

    Each result dict contains:
      id, learner_profile, n_surfaced, per, skipped, feedback_messages, errors_summary
    """
    from bareun_common.schemas import PhonemeTimestamp
    from bareun_feedback import attach_l1_signatures, build_feedback
    from bareun_g2p import hangul_to_ksampa, to_g2p_result
    from bareun_scoring import diagnose_utterance

    # Use shared eval_golden cache infrastructure when available.
    try:
        from eval_golden import (
            CachedASR,
            build_or_load_cache,
            load_cached_asr,
            save_cached_asr,
        )
        has_eval_golden = True
    except ImportError:
        has_eval_golden = False

    results = []
    for row in rows:
        utt_id = row.get("id", row.get("utt_id", "unknown"))
        canonical_text = row.get("canonical_text", row.get("text", ""))
        learner_profile = row.get("learner_profile", "native")

        # ------------------------------------------------------------------
        # 1. Try warm cache first.
        # ------------------------------------------------------------------
        cached = None
        if has_eval_golden and not rebuild_cache:
            cached = load_cached_asr(utt_id)

        # ------------------------------------------------------------------
        # 2. If no cache and recognizer available, run forward pass.
        # ------------------------------------------------------------------
        if cached is None and recognizer is not None:
            audio_path = row.get("audio_path", "")
            if audio_path:
                try:
                    import numpy as np
                    import soundfile as sf

                    audio, sr = sf.read(audio_path, dtype="float32")
                    if audio.ndim > 1:
                        audio = audio.mean(axis=1)
                    out = recognizer.transcribe_full(audio, sample_rate=sr)
                    if has_eval_golden:
                        c = CachedASR(
                            logits=out.logits.astype("float32", copy=False),
                            emission_frames=list(out.emission_frames),
                            phoneme_tokens=list(out.result.phoneme_tokens),
                            phoneme_posteriors=list(out.result.phoneme_posteriors),
                            timestamps_start=out.result.timestamps_start,
                            timestamps_end=out.result.timestamps_end,
                            sample_rate=int(sr),
                            vocab_version=str(out.result.vocab_version),
                            audio_path=audio_path,
                        )
                        save_cached_asr(utt_id, c)
                        cached = c
                    else:
                        # minimal inline struct
                        cached = out.result
                except Exception as e:
                    results.append({
                        "id": utt_id,
                        "learner_profile": learner_profile,
                        "n_surfaced": 0,
                        "per": 1.0,
                        "skipped": True,
                        "skipped_reason": f"ASR error: {e}",
                        "feedback_messages": [],
                        "errors_summary": [],
                    })
                    continue

        # ------------------------------------------------------------------
        # 3. If still no cached ASR, skip this row (dry-run / cache miss).
        # ------------------------------------------------------------------
        if cached is None:
            results.append({
                "id": utt_id,
                "learner_profile": learner_profile,
                "n_surfaced": 0,
                "per": 0.0,
                "skipped": True,
                "skipped_reason": "no_cache_no_recognizer",
                "feedback_messages": [],
                "errors_summary": [],
            })
            continue

        # ------------------------------------------------------------------
        # 4. G2P + diagnose + feedback (CPU, fast).
        # ------------------------------------------------------------------
        try:
            g2p_out = to_g2p_result(canonical_text)
            canonical_phonemes = hangul_to_ksampa(g2p_out.pronunciation)

            if hasattr(cached, "timestamps_start"):
                ts_start = cached.timestamps_start
                ts_end = cached.timestamps_end
            else:
                ts_start = []
                ts_end = []

            timestamps = [
                PhonemeTimestamp(
                    phoneme=tok,
                    start=float(ts_start[i]) if i < len(ts_start) else 0.0,
                    end=float(ts_end[i]) if i < len(ts_end) else 0.0,
                )
                for i, tok in enumerate(cached.phoneme_tokens)
            ]

            diag = diagnose_utterance(
                canonical_phonemes=canonical_phonemes,
                realized_phonemes=list(cached.phoneme_tokens),
                realized_timestamps=timestamps,
                canonical_pronunciation=g2p_out.pronunciation,
                rule_traces=g2p_out.rule_traces,
                realized_posteriors=list(cached.phoneme_posteriors),
                logits=cached.logits,
                emission_frames=list(cached.emission_frames),
                vocab=vocab,
                min_posterior=min_posterior,
                max_len_deviation=0.5,
                max_error_rate=0.30,
            )

            enriched = diag.errors
            if learner_profile.startswith("L2:"):
                try:
                    from bareun_common.taxonomy import L1
                    l1_code = learner_profile.split(":", 1)[1]
                    l1_map = {"ZH": "CHINA", "JA": "JAPAN", "VI": "VIETNAM"}
                    enriched = attach_l1_signatures(diag.errors, L1(l1_map.get(l1_code, l1_code)))
                except Exception:
                    pass

            feedback = build_feedback(
                errors=enriched,
                input_text=canonical_text,
                surface_policy=surface_policy,
            )

            per = (
                _levenshtein(canonical_phonemes, list(cached.phoneme_tokens))
                / max(1, len(canonical_phonemes))
            )

            results.append({
                "id": utt_id,
                "learner_profile": learner_profile,
                "n_surfaced": len(feedback.messages),
                "per": per,
                "skipped": bool(diag.skipped_reason),
                "skipped_reason": diag.skipped_reason,
                "feedback_messages": [
                    {
                        "text": m.text,
                        "canonical": getattr(m, "canonical", None),
                        "realized": getattr(m, "realized", None),
                    }
                    for m in feedback.messages
                ],
                "errors_summary": [
                    {
                        "form": e.tags.error_form.value if e.tags.error_form else None,
                        "canon": e.op.canon,
                        "realized": e.op.realized,
                    }
                    for e in enriched
                ],
            })
        except Exception as exc:
            results.append({
                "id": utt_id,
                "learner_profile": learner_profile,
                "n_surfaced": 0,
                "per": 0.0,
                "skipped": True,
                "skipped_reason": f"diagnosis_error: {exc}",
                "feedback_messages": [],
                "errors_summary": [],
            })

    return results


# ---------------------------------------------------------------------------
# Aggregation: compute 3-metric frame per slice
# ---------------------------------------------------------------------------


def _aggregate_slice(results: list[dict], slice_name: str) -> MetricSummary:
    n = len(results)
    if n == 0:
        return MetricSummary(
            slice_name=slice_name, n_utts=0,
            native_surface_rate=float("nan"),
            L2_recall=float("nan"),
            L2_silence_rate=float("nan"),
            avg_per=float("nan"),
            skipped_rate=float("nan"),
            empty_feedback_rate=float("nan"),
        )

    is_native_slice = "L2" not in slice_name
    is_l2_slice = "L2" in slice_name

    sum_surfaced = sum(r["n_surfaced"] for r in results)
    n_any_msg = sum(1 for r in results if r["n_surfaced"] > 0)
    n_silence = sum(1 for r in results if r["n_surfaced"] == 0)
    n_skipped = sum(1 for r in results if r.get("skipped", False))
    sum_per = sum(r["per"] for r in results)

    native_surface_rate = (sum_surfaced / n) if is_native_slice else float("nan")
    L2_recall = (n_any_msg / n) if is_l2_slice else float("nan")
    L2_silence_rate = (n_silence / n) if is_l2_slice else float("nan")

    # Native sub-classification (only meaningful for native slice, and only
    # when feedback_messages carry canonical/realized fields).
    std_viol_rate = float("nan")
    nonstd_var_rate = float("nan")
    sys_err_rate = float("nan")

    if is_native_slice:
        msg_counts: Counter = Counter()
        total_msgs = 0
        for r in results:
            per = r["per"]
            for msg in r.get("feedback_messages", []):
                bucket = _classify_substitution(msg.get("canonical"), msg.get("realized"), per)
                msg_counts[bucket] += 1
                total_msgs += 1
        if total_msgs > 0:
            std_viol_rate = msg_counts["standard_violation"] / total_msgs
            nonstd_var_rate = msg_counts["nonstandard_variation"] / total_msgs
            sys_err_rate = msg_counts["system_error"] / total_msgs

    return MetricSummary(
        slice_name=slice_name,
        n_utts=n,
        native_surface_rate=native_surface_rate,
        L2_recall=L2_recall,
        L2_silence_rate=L2_silence_rate,
        avg_per=sum_per / n,
        skipped_rate=n_skipped / n,
        empty_feedback_rate=n_silence / n,
        native_std_violation_rate=std_viol_rate,
        native_nonstandard_variation_rate=nonstd_var_rate,
        native_system_error_rate=sys_err_rate,
    )


def _compute_slices(results: list[dict]) -> list[MetricSummary]:
    """Compute slices: overall, native, L2:ALL, L2:ZH, L2:JA, L2:VI."""
    by_profile: dict[str, list[dict]] = defaultdict(list)
    native_rows = []
    l2_rows = []
    for r in results:
        lp = r.get("learner_profile", "native")
        by_profile[lp].append(r)
        if lp == "native":
            native_rows.append(r)
        elif lp.startswith("L2:"):
            l2_rows.append(r)

    slices = [_aggregate_slice(results, "overall")]
    if native_rows:
        slices.append(_aggregate_slice(native_rows, "native"))
    if l2_rows:
        slices.append(_aggregate_slice(l2_rows, "L2:ALL"))
    for cohort in ("L2:ZH", "L2:JA", "L2:VI"):
        rows = by_profile.get(cohort, [])
        if rows:
            slices.append(_aggregate_slice(rows, cohort))

    return slices


# ---------------------------------------------------------------------------
# Output: JSON + Prometheus text format
# ---------------------------------------------------------------------------


def _to_prom_text(report: DailyReport) -> str:
    """Emit Prometheus exposition format for pushgateway or textfile collector."""
    lines = []
    run_date = report.run_date

    def _metric(name: str, help_text: str, mtype: str) -> None:
        lines.append(f"# HELP {name} {help_text}")
        lines.append(f"# TYPE {name} gauge")

    _metric(
        "bareun_native_surface_rate",
        "Average FeedbackMessages per native utterance (3-metric frame)",
        "gauge",
    )
    _metric(
        "bareun_l2_recall",
        "Fraction of L2 utterances with >=1 surfaced FeedbackMessage (3-metric frame)",
        "gauge",
    )
    _metric(
        "bareun_l2_silence_rate",
        "Fraction of L2 utterances with 0 surfaced FeedbackMessages (3-metric frame)",
        "gauge",
    )
    _metric("bareun_avg_per", "Average phoneme error rate for the slice", "gauge")
    _metric("bareun_skipped_rate", "Fraction of utterances skipped (too noisy for diagnosis)", "gauge")
    _metric("bareun_3metric_n_utts", "Number of utterances in this slice", "gauge")

    base_labels = f'surface_policy="{report.surface_policy}",run_date="{run_date}"'

    for s in report.slices:
        sl = s.slice_name
        labels = f'{base_labels},slice="{sl}"'

        def _gauge(metric_name: str, value: float) -> None:
            if value != value:  # NaN
                return
            lines.append(f'{metric_name}{{{labels}}} {value:.6f}')

        _gauge("bareun_native_surface_rate", s.native_surface_rate)
        _gauge("bareun_l2_recall", s.L2_recall)
        _gauge("bareun_l2_silence_rate", s.L2_silence_rate)
        _gauge("bareun_avg_per", s.avg_per)
        _gauge("bareun_skipped_rate", s.skipped_rate)
        lines.append(f'bareun_3metric_n_utts{{{labels}}} {s.n_utts}')

        # Sub-classification (native only)
        if not (s.native_std_violation_rate != s.native_std_violation_rate):
            _gauge("bareun_native_std_violation_rate", s.native_std_violation_rate)
        if not (s.native_nonstandard_variation_rate != s.native_nonstandard_variation_rate):
            _gauge("bareun_native_nonstandard_variation_rate", s.native_nonstandard_variation_rate)
        if not (s.native_system_error_rate != s.native_system_error_rate):
            _gauge("bareun_native_system_error_rate", s.native_system_error_rate)

    return "\n".join(lines) + "\n"


def _push_to_gateway(prom_text: str, url: str, job: str) -> None:
    """HTTP PUT to Prometheus pushgateway."""
    endpoint = f"{url.rstrip('/')}/metrics/job/{job}"
    data = prom_text.encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=data,
        method="PUT",
        headers={"Content-Type": "text/plain; version=0.0.4; charset=utf-8"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        status = resp.status
    print(f"[push] PUT {endpoint} -> HTTP {status}")


# ---------------------------------------------------------------------------
# Manifest loading
# ---------------------------------------------------------------------------


def _load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Daily 3-metric frame measurement (native_surface_rate / L2_recall / L2_silence_rate)"
    )
    ap.add_argument(
        "--golden-manifest",
        type=Path,
        default=REPO_AI / "data" / "golden" / "manifest.jsonl",
        help="Golden manifest JSONL (default: AI/data/golden/manifest.jsonl)",
    )
    ap.add_argument(
        "--vocab",
        type=Path,
        default=REPO_AI / "data" / "dataset_build" / "artifacts" / "combined" / "vocab.json",
        help="K-SAMPA vocab.json",
    )
    ap.add_argument(
        "--checkpoint",
        type=Path,
        default=None,
        help="ASR checkpoint path (optional; required only if cache is cold)",
    )
    ap.add_argument(
        "--prod-manifest",
        type=Path,
        default=None,
        help="Production utterance manifest JSONL (optional; sampled daily)",
    )
    ap.add_argument(
        "--prod-sample-n",
        type=int,
        default=200,
        help="Number of production utterances to sample per cohort (default: 200)",
    )
    ap.add_argument(
        "--prod-seed",
        type=int,
        default=None,
        help="Random seed for production sampling (default: date-derived)",
    )
    ap.add_argument(
        "--surface-policy",
        choices=["all", "l1_only"],
        default="all",
        help="surface_policy passed to build_feedback (default: all)",
    )
    ap.add_argument(
        "--min-posterior",
        type=float,
        default=0.20,
        help="min_posterior threshold for diagnose_utterance (default: 0.20)",
    )
    ap.add_argument(
        "--out-json",
        type=Path,
        default=None,
        help="Write full report as JSON to this path",
    )
    ap.add_argument(
        "--out-prom",
        type=Path,
        default=None,
        help="Write Prometheus text exposition to this path (textfile collector)",
    )
    ap.add_argument(
        "--pushgateway-url",
        type=str,
        default=None,
        help="Prometheus pushgateway base URL (e.g. http://pushgateway:9091)",
    )
    ap.add_argument(
        "--job-label",
        type=str,
        default="bareun_3metric_daily",
        help="Pushgateway job label (default: bareun_3metric_daily)",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip GPU; use cached ASR only; do not sample production utterances",
    )
    ap.add_argument(
        "--rebuild-cache",
        action="store_true",
        help="Force re-run ASR forward pass even if cache exists",
    )
    ap.add_argument(
        "--run-date",
        type=str,
        default=None,
        help="Override run date label (YYYY-MM-DD); defaults to today",
    )
    return ap


def main() -> None:
    import datetime

    ap = build_parser()
    args = ap.parse_args()

    run_date = args.run_date or datetime.date.today().isoformat()
    t0 = time.time()

    # ------------------------------------------------------------------
    # 1. Load vocab
    # ------------------------------------------------------------------
    if not args.vocab.exists():
        print(f"[error] vocab not found: {args.vocab}", file=sys.stderr)
        sys.exit(1)
    vocab: dict[str, int] = json.loads(args.vocab.read_text())
    print(f"[vocab] loaded {len(vocab)} tokens from {args.vocab}")

    # ------------------------------------------------------------------
    # 2. Optionally load ASR recognizer (for cold-cache runs)
    # ------------------------------------------------------------------
    recognizer = None
    if not args.dry_run and args.checkpoint is not None:
        if args.checkpoint.exists():
            try:
                from bareun_asr import PhonemeRecognizer
                print(f"[asr] loading recognizer from {args.checkpoint} ...")
                recognizer = PhonemeRecognizer.from_checkpoint(args.checkpoint, vocab=vocab)
                print("[asr] recognizer ready")
            except Exception as exc:
                print(f"[warn] could not load recognizer ({exc}); will use cache only", file=sys.stderr)
        else:
            print(f"[warn] checkpoint not found: {args.checkpoint}; will use cache only", file=sys.stderr)

    # ------------------------------------------------------------------
    # 3. Load golden manifest
    # ------------------------------------------------------------------
    errors: list[str] = []
    golden_rows: list[dict] = []
    if args.golden_manifest.exists():
        golden_rows = _load_jsonl(args.golden_manifest)
        print(f"[golden] loaded {len(golden_rows)} rows from {args.golden_manifest}")
    else:
        msg = f"golden manifest not found: {args.golden_manifest}"
        print(f"[warn] {msg}", file=sys.stderr)
        errors.append(msg)

    # ------------------------------------------------------------------
    # 4. Optionally load production manifest (sampled)
    # ------------------------------------------------------------------
    prod_rows: list[dict] = []
    if not args.dry_run and args.prod_manifest is not None:
        if args.prod_manifest.exists():
            all_prod = _load_jsonl(args.prod_manifest)
            seed = args.prod_seed or int(run_date.replace("-", ""))
            rng = random.Random(seed)
            # Stratified sample: try to balance by learner_profile
            by_profile: dict[str, list[dict]] = defaultdict(list)
            for r in all_prod:
                by_profile[r.get("learner_profile", "native")].append(r)
            for profile, rows in by_profile.items():
                n_take = min(len(rows), args.prod_sample_n)
                prod_rows.extend(rng.sample(rows, n_take))
            print(
                f"[prod] sampled {len(prod_rows)} utterances from {args.prod_manifest} "
                f"(N_total={len(all_prod)}, seed={seed})"
            )
        else:
            msg = f"prod manifest not found: {args.prod_manifest}"
            print(f"[warn] {msg}", file=sys.stderr)
            errors.append(msg)

    # ------------------------------------------------------------------
    # 5. Combine golden + prod rows, deduplicate by id
    # ------------------------------------------------------------------
    all_rows: list[dict] = []
    seen_ids: set[str] = set()
    for r in golden_rows + prod_rows:
        uid = r.get("id", r.get("utt_id", ""))
        if uid not in seen_ids:
            seen_ids.add(uid)
            all_rows.append(r)

    if not all_rows:
        print("[error] no utterances to evaluate — aborting", file=sys.stderr)
        sys.exit(1)

    print(f"[eval] {len(all_rows)} total utterances (golden={len(golden_rows)}, prod_sampled={len(prod_rows)})")

    # ------------------------------------------------------------------
    # 6. Diagnose all rows
    # ------------------------------------------------------------------
    results = _run_diagnosis(
        all_rows,
        vocab=vocab,
        min_posterior=args.min_posterior,
        surface_policy=args.surface_policy,
        recognizer=recognizer,
        rebuild_cache=args.rebuild_cache,
    )

    n_skipped_total = sum(1 for r in results if r.get("skipped", False))
    print(f"[eval] done — {len(results)} results, {n_skipped_total} skipped (cache miss / error)")

    # ------------------------------------------------------------------
    # 7. Aggregate slices
    # ------------------------------------------------------------------
    slices = _compute_slices(results)

    report = DailyReport(
        run_date=run_date,
        surface_policy=args.surface_policy,
        min_posterior=args.min_posterior,
        n_golden=len(golden_rows),
        n_prod_sampled=len(prod_rows),
        slices=slices,
        wall_seconds=time.time() - t0,
        errors=errors,
    )

    # ------------------------------------------------------------------
    # 8. Print summary table
    # ------------------------------------------------------------------
    print(f"\n=== 3-Metric Frame ({run_date}) | surface_policy={report.surface_policy} ===\n")
    print(f"{'slice':<14} {'n':>6} {'native_surface_rate':>20} {'L2_recall':>12} {'L2_silence_rate':>16} {'avg_per':>9}")
    print("-" * 82)
    for s in slices:
        def _fmt(v: float, pct: bool = False) -> str:
            if v != v:
                return "      n/a"
            if pct:
                return f"{v:>8.1%}"
            return f"{v:>9.4f}"

        print(
            f"{s.slice_name:<14} {s.n_utts:>6} "
            f"{_fmt(s.native_surface_rate):>20} "
            f"{_fmt(s.L2_recall, pct=True):>12} "
            f"{_fmt(s.L2_silence_rate, pct=True):>16} "
            f"{_fmt(s.avg_per):>9}"
        )
    print()

    # ------------------------------------------------------------------
    # 9. Output JSON
    # ------------------------------------------------------------------
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)

        def _default(o):
            import math
            if isinstance(o, float) and math.isnan(o):
                return None
            raise TypeError(f"Not serializable: {type(o)}")

        report_dict = {
            "run_date": report.run_date,
            "surface_policy": report.surface_policy,
            "min_posterior": report.min_posterior,
            "n_golden": report.n_golden,
            "n_prod_sampled": report.n_prod_sampled,
            "wall_seconds": report.wall_seconds,
            "errors": report.errors,
            "slices": [asdict(s) for s in report.slices],
        }
        args.out_json.write_text(json.dumps(report_dict, ensure_ascii=False, default=_default, indent=2))
        print(f"[out] JSON report -> {args.out_json}")

    # ------------------------------------------------------------------
    # 10. Output Prometheus text
    # ------------------------------------------------------------------
    prom_text = _to_prom_text(report)

    if args.out_prom:
        args.out_prom.parent.mkdir(parents=True, exist_ok=True)
        args.out_prom.write_text(prom_text)
        print(f"[out] Prometheus textfile -> {args.out_prom}")

    if args.pushgateway_url:
        try:
            _push_to_gateway(prom_text, args.pushgateway_url, args.job_label)
        except Exception as exc:
            print(f"[warn] pushgateway push failed: {exc}", file=sys.stderr)
            errors.append(f"pushgateway_push_failed: {exc}")

    print(f"[done] wall={report.wall_seconds:.1f}s")


if __name__ == "__main__":
    main()
