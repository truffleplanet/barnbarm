"""Real-logit GOP sweep across AIHub L2 + Seoul/Zeroth native data.

Two questions this script answers:

1.  What does the GOP-ratio distribution actually look like when computed
    against ground-truth phoneme spans on a large, phoneme-aligned L2
    corpus?  We currently default `max_gop_ratio_suppress=0.75` purely on
    a tiny pilot — this sweep gives us the data-driven recommendation.

2.  Was the "native_FP_rate" frame a useful one?  We replace the single
    metric with three:

      * `native_surface_rate` — avg surfaced FeedbackMessages / native utt
      * `L2_recall` — fraction of L2 utts in which we surface ≥1 message
      * `L2_silence_rate` — fraction of L2 utts where we surface 0 msgs

    Measured at `surface_policy=all` (the S1 decision), with `l1_only`
    kept as a comparison baseline.

We deliberately do **not** try to forward-pass the entire 511,704-utt L2
manifest on a single V100 — that would take days.  Instead, a stratified
random sample (per-L1 quota for L2, per-source quota for native) is more
than enough for the threshold/frame questions and finishes in <30 min.

Usage::

    cd AI && VIRTUAL_ENV= CUDA_VISIBLE_DEVICES=3 \\
        uv run python scripts/gop_realogit_sweep.py \\
            --l2-per-cohort 1000 \\
            --native-per-source 1000 \\
            --out-root outputs/gop-realogit-sweep-2026-05-19

The script is GPU-3 hard-pinned in the suggested invocation; we honour
whatever ``CUDA_VISIBLE_DEVICES`` the caller passes — no further GPU
selection inside the script.  Cached forward-pass outputs live under
``<out-root>/cache/<utt_id>.npz`` and are reused on re-runs.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import random
import sys
import time
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

REPO_AI = Path(__file__).resolve().parents[1]
DATA_REPO_AI = Path("/home/j-k14a302/S14P31A302/AI")  # main repo with audio + ckpt

L2_MANIFEST = DATA_REPO_AI / "datasets" / "aihub_l2_korean" / "manifest_pronunciation.v2.jsonl"
NATIVE_VAL = (
    DATA_REPO_AI / "data" / "dataset_build" / "artifacts" / "combined" / "manifest_val.jsonl"
)
NATIVE_TEST = (
    DATA_REPO_AI / "data" / "dataset_build" / "artifacts" / "combined" / "manifest_test.jsonl"
)
NATIVE_VOCAB = DATA_REPO_AI / "data" / "dataset_build" / "artifacts" / "combined" / "vocab.json"
NATIVE_DATA_ROOT = DATA_REPO_AI / "data"
SEOUL_PREFIX = DATA_REPO_AI / "data" / "dataset_build" / "artifacts" / "seoul_processed"

DEFAULT_CHECKPOINT = (
    DATA_REPO_AI / "outputs" / "2026-05-07" / "10-51-08" / "checkpoints" / "checkpoint-49075"
)


# ---------------------------------------------------------------------------
# Sampling
# ---------------------------------------------------------------------------


def _stratified_l2_sample(
    manifest_path: Path,
    per_cohort: int,
    seed: int,
    cohorts: tuple[str, ...] = ("VI", "ZH", "JA"),
) -> list[dict]:
    """Reservoir-style stratified sample from L2 manifest (one pass)."""
    rng = random.Random(seed)
    buckets: dict[str, list[dict]] = {c: [] for c in cohorts}
    n_seen: Counter = Counter()
    with manifest_path.open() as f:
        for line in f:
            rec = json.loads(line)
            l1 = rec.get("l1_code")
            if l1 not in buckets:
                continue
            # We want utterances that have phoneme_alignment (forced-boundary
            # GOP requires it). v2 manifest always carries it, but defensive.
            if not rec.get("phoneme_alignment"):
                continue
            n_seen[l1] += 1
            bucket = buckets[l1]
            if len(bucket) < per_cohort:
                bucket.append(rec)
            else:
                j = rng.randrange(n_seen[l1])
                if j < per_cohort:
                    bucket[j] = rec
    return [r for c in cohorts for r in buckets[c]]


def _stratified_native_sample(
    paths: tuple[Path, ...],
    per_source: int,
    seed: int,
    sources: tuple[str, ...] = ("seoul", "zeroth_korean"),
) -> list[dict]:
    rng = random.Random(seed)
    buckets: dict[str, list[dict]] = {s: [] for s in sources}
    n_seen: Counter = Counter()
    for p in paths:
        with p.open() as f:
            for line in f:
                rec = json.loads(line)
                src = rec.get("source")
                if src not in buckets:
                    continue
                n_seen[src] += 1
                bucket = buckets[src]
                if len(bucket) < per_source:
                    bucket.append(rec)
                else:
                    j = rng.randrange(n_seen[src])
                    if j < per_source:
                        bucket[j] = rec
    return [r for s in sources for r in buckets[s]]


# ---------------------------------------------------------------------------
# Audio I/O
# ---------------------------------------------------------------------------


def _resolve_wav(rec: dict) -> str:
    """Return audio path or URI.

    L2 records ship absolute zip:// URIs in ``wav`` (no path expansion needed).
    Native records use the seoul/zeroth source split documented in CLAUDE.md.
    """
    wav = rec["wav"]
    if wav.startswith("zip://") or wav.startswith("/"):
        return wav
    src = rec.get("source")
    if src == "seoul":
        return str(SEOUL_PREFIX / wav)
    return str(NATIVE_DATA_ROOT / wav)


def _load_audio(path: str, target_sr: int) -> np.ndarray:
    import soundfile as sf
    import torch
    import torchaudio.functional as taf

    if path.startswith("zip://"):
        zip_part, inner = path[len("zip://") :].split("!/", 1)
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
        t = taf.resample(t, sr, target_sr)
        audio = t.squeeze(0).numpy().astype(np.float32)
    return audio


# ---------------------------------------------------------------------------
# Forward pass + cache
# ---------------------------------------------------------------------------


@dataclass
class CachedASR:
    logits: np.ndarray
    emission_frames: list[int]
    phoneme_tokens: list[str]
    phoneme_posteriors: list[float]
    timestamps_start: np.ndarray
    timestamps_end: np.ndarray


def _cache_paths(cache_root: Path, utt_id: str) -> tuple[Path, Path]:
    safe = utt_id.replace("/", "_")
    return cache_root / f"{safe}.npz", cache_root / f"{safe}.json"


def _load_cache(cache_root: Path, utt_id: str) -> CachedASR | None:
    npz, meta = _cache_paths(cache_root, utt_id)
    if not npz.exists() or not meta.exists():
        return None
    try:
        data = np.load(npz, allow_pickle=False)
        m = json.loads(meta.read_text())
    except Exception:
        return None
    return CachedASR(
        logits=data["logits"].astype(np.float32, copy=False),
        emission_frames=[int(x) for x in data["emission_frames"].tolist()],
        phoneme_tokens=list(m["phoneme_tokens"]),
        phoneme_posteriors=[float(x) for x in data["phoneme_posteriors"].tolist()],
        timestamps_start=data["timestamps_start"].astype(np.float32, copy=False),
        timestamps_end=data["timestamps_end"].astype(np.float32, copy=False),
    )


def _save_cache(cache_root: Path, utt_id: str, c: CachedASR) -> None:
    cache_root.mkdir(parents=True, exist_ok=True)
    npz, meta = _cache_paths(cache_root, utt_id)
    np.savez(
        npz,
        logits=c.logits,
        emission_frames=np.asarray(c.emission_frames, dtype=np.int32),
        phoneme_posteriors=np.asarray(c.phoneme_posteriors, dtype=np.float32),
        timestamps_start=c.timestamps_start.astype(np.float32, copy=False),
        timestamps_end=c.timestamps_end.astype(np.float32, copy=False),
    )
    meta.write_text(json.dumps({"phoneme_tokens": list(c.phoneme_tokens)}, ensure_ascii=False))


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------


def _g2p_canonical(text: str) -> tuple[str, list[str], list]:
    """Return (pronunciation, ksampa, rule_traces) for an orthographic text."""
    from bareun_g2p import hangul_to_ksampa, to_g2p_result

    g = to_g2p_result(text)
    return g.pronunciation, hangul_to_ksampa(g.pronunciation), g.rule_traces


def _native_canonical(rec: dict) -> tuple[str, str, list[str], list]:
    """Native: use `prono` (gold pronunciation) + `phonemes` (gold K-SAMPA).

    Falls back to G2P over `ortho` if either is missing. Rule traces come
    from running G2P on `ortho` (we need them for diagnosis even when the
    phoneme sequence is gold).
    """
    from bareun_g2p import hangul_to_ksampa, to_g2p_result

    ortho = rec.get("ortho", "")
    g = to_g2p_result(ortho)
    if rec.get("phonemes"):
        phonemes = rec["phonemes"].split()
        prono = rec.get("prono") or g.pronunciation
    else:
        phonemes = hangul_to_ksampa(g.pronunciation)
        prono = g.pronunciation
    return ortho, prono, phonemes, g.rule_traces


def _l2_canonical(rec: dict) -> tuple[str, str, list[str], list, list[dict]]:
    """L2: use `prompt` (orthographic) → G2P, plus `phoneme_alignment` for
    forced-boundary GOP. We trust G2P canonical over the raw `phoneme_alignment`
    phonemes because the alignment tokens use a slightly different convention
    in some records; the alignment is still valid as timing ground truth
    when its phoneme list matches the G2P-derived canonical sequence.

    Returns (text, prono, canonical_phonemes, rule_traces, phoneme_alignment).

    NOTE: if alignment length != canonical length, forced-boundary GOP would
    silently fail at the canon_idx lookup; we return the alignment as-is and
    let `compute_forced_boundary_gop` handle the mismatch (it skips ops with
    out-of-range canon_idx).
    """
    text = rec.get("prompt", "")
    prono, canonical, traces = _g2p_canonical(text)
    return text, prono, canonical, traces, rec.get("phoneme_alignment", [])


def run_sweep(args: argparse.Namespace) -> None:
    import torch
    from bareun_asr import PhonemeRecognizer

    out_root = Path(args.out_root)
    cache_root = out_root / "cache"
    out_root.mkdir(parents=True, exist_ok=True)
    cache_root.mkdir(parents=True, exist_ok=True)

    # ---- Sample selection ------------------------------------------------
    print(f"[sample] L2 stratified: {args.l2_per_cohort}/L1 x 3 cohorts", flush=True)
    l2_rows = _stratified_l2_sample(L2_MANIFEST, args.l2_per_cohort, args.seed)
    print(f"  → got {len(l2_rows)} L2 rows", flush=True)

    print(f"[sample] native stratified: {args.native_per_source}/source x 2", flush=True)
    native_rows = _stratified_native_sample(
        (NATIVE_VAL, NATIVE_TEST), args.native_per_source, args.seed
    )
    print(f"  → got {len(native_rows)} native rows", flush=True)

    # Persist the sample id list — reproducibility.
    sample_meta = {
        "seed": args.seed,
        "l2_per_cohort": args.l2_per_cohort,
        "native_per_source": args.native_per_source,
        "l2_ids": [r["id"] for r in l2_rows],
        "native_ids": [r["id"] for r in native_rows],
    }
    (out_root / "sample_meta.json").write_text(
        json.dumps(sample_meta, ensure_ascii=False, indent=2)
    )

    # ---- Recognizer ------------------------------------------------------
    device = args.device
    if device is None:
        device = "cuda:0" if torch.cuda.is_available() else "cpu"
    print(f"[model] loading {args.checkpoint} on {device}", flush=True)
    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=args.checkpoint, vocab_path=args.vocab, device=device
    )

    # ---- Forward pass + cache -------------------------------------------
    all_rows: list[tuple[str, dict]] = []
    for r in l2_rows:
        all_rows.append(("l2", r))
    for r in native_rows:
        all_rows.append(("native", r))

    n_hit = 0
    n_miss = 0
    n_fail = 0
    t0 = time.time()
    cache_map: dict[str, CachedASR] = {}
    for i, (_kind, rec_row) in enumerate(all_rows, 1):
        uid = rec_row["id"]
        cached = _load_cache(cache_root, uid)
        if cached is not None:
            cache_map[uid] = cached
            n_hit += 1
            continue
        try:
            audio = _load_audio(_resolve_wav(rec_row), target_sr=rec.sample_rate)
            out = rec.transcribe_full(audio, sample_rate=rec.sample_rate)
            c = CachedASR(
                logits=out.logits.astype(np.float32, copy=False),
                emission_frames=list(out.emission_frames),
                phoneme_tokens=list(out.result.phoneme_tokens),
                phoneme_posteriors=list(out.result.phoneme_posteriors),
                timestamps_start=np.asarray(
                    [t.start for t in out.result.timestamps], dtype=np.float32
                ),
                timestamps_end=np.asarray([t.end for t in out.result.timestamps], dtype=np.float32),
            )
            _save_cache(cache_root, uid, c)
            cache_map[uid] = c
            n_miss += 1
        except Exception as e:
            n_fail += 1
            if n_fail <= 10:
                print(f"  [fail] {uid}: {type(e).__name__}: {e}", flush=True)
        if i % 200 == 0:
            elapsed = time.time() - t0
            rate = i / max(1e-6, elapsed)
            eta = (len(all_rows) - i) / max(1e-6, rate)
            print(
                f"  [fwd] {i}/{len(all_rows)} hits={n_hit} misses={n_miss} "
                f"fail={n_fail} rate={rate:.1f}/s eta={eta:.0f}s",
                flush=True,
            )
    print(
        f"[fwd] done — total={len(all_rows)} hits={n_hit} misses={n_miss} "
        f"fail={n_fail} in {time.time() - t0:.1f}s",
        flush=True,
    )

    # ---- Phase 2: GOP + diagnose for each (kind, surface_policy, gop_method) ----
    print("[phase2] diagnose with two GOP methods x two surface policies", flush=True)
    aggregator = _build_metrics(cache_map, all_rows, rec.vocab)
    aggregator.write_outputs(out_root, args)

    print("[done] outputs written to:", out_root, flush=True)


# ---------------------------------------------------------------------------
# Diagnosis + metric aggregation
# ---------------------------------------------------------------------------


@dataclass
class _PerUttRecord:
    utt_id: str
    kind: str  # 'l2' | 'native'
    cohort: str  # L1 code for L2, source for native
    n_messages: int
    n_l1_matched: int
    n_errors: int
    skipped_reason: str | None
    per: float
    gop_method: str
    surface_policy: str
    # GOP detail
    gop_ratios: list[float] = field(default_factory=list)
    gop_durations_ms: list[int] = field(default_factory=list)
    gop_is_short: list[bool] = field(default_factory=list)
    gop_phonemes: list[str] = field(default_factory=list)  # canon phoneme each ratio came from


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


def _build_metrics(
    cache_map: dict[str, CachedASR],
    all_rows: list[tuple[str, dict]],
    vocab: dict[str, int],
) -> _Aggregator:
    from bareun_common.schemas import PhonemeTimestamp
    from bareun_common.taxonomy import L1
    from bareun_feedback import attach_l1_signatures, build_feedback
    from bareun_scoring import diagnose_utterance
    from bareun_scoring.alignment import align_phonemes
    from bareun_scoring.confidence import (
        compute_forced_boundary_gop,
        compute_substitution_gop,
    )

    agg = _Aggregator()

    l1_names = {"VI": "Vietnamese", "ZH": "Chinese", "JA": "Japanese"}

    for kind, row in all_rows:
        uid = row["id"]
        cached = cache_map.get(uid)
        if cached is None:
            continue

        # Canonicalize.
        if kind == "l2":
            text, prono, canonical, traces, phoneme_alignment = _l2_canonical(row)
            cohort = row.get("l1_code", "?")
        else:
            text, prono, canonical, traces = _native_canonical(row)
            phoneme_alignment = None
            cohort = row.get("source", "?")

        timestamps = [
            PhonemeTimestamp(
                phoneme=tok,
                start=float(cached.timestamps_start[i]),
                end=float(cached.timestamps_end[i]),
            )
            for i, tok in enumerate(cached.phoneme_tokens)
        ]

        per = (
            _levenshtein(canonical, cached.phoneme_tokens) / max(1, len(canonical))
            if canonical
            else 0.0
        )

        # Standalone GOP distribution capture (independent of diagnose's
        # internal gating): align canonical ↔ realized then compute both
        # GOP methods directly so we get every substitute op's ratio.
        align_ops = align_phonemes(canonical, cached.phoneme_tokens)
        gop_soft = compute_substitution_gop(
            logits=cached.logits,
            emission_frames=cached.emission_frames,
            alignment=align_ops,
            vocab=vocab,
        )
        gop_fb: dict = {}
        if kind == "l2" and phoneme_alignment:
            # Forced-boundary only meaningful when alignment matches canonical
            # length (otherwise canon_idx lookups silently drop).
            try:
                gop_fb = compute_forced_boundary_gop(
                    logits=cached.logits,
                    alignment=align_ops,
                    vocab=vocab,
                    phoneme_alignment=phoneme_alignment,
                    emission_frames=cached.emission_frames,
                )
            except Exception:
                gop_fb = {}

        # Capture GOP ratios with per-method tags.
        for ai, op in enumerate(align_ops):
            if op.op != "substitute" or op.canon is None:
                continue
            if ai in gop_soft:
                g = gop_soft[ai]
                agg.gop_records.append(
                    {
                        "kind": kind,
                        "cohort": cohort,
                        "method": "soft_boundary",
                        "phoneme": op.canon,
                        "ratio": g.ratio,
                        "canonical_posterior": g.canonical_posterior,
                        "realized_posterior": g.realized_posterior,
                    }
                )
            if ai in gop_fb:
                g = gop_fb[ai]
                agg.gop_records.append(
                    {
                        "kind": kind,
                        "cohort": cohort,
                        "method": "forced_boundary",
                        "phoneme": op.canon,
                        "ratio": g.ratio,
                        "canonical_posterior": g.canonical_posterior,
                        "realized_posterior": g.realized_posterior,
                        "duration_ms": g.duration_ms,
                        "is_short": g.is_short_phoneme,
                        "fallback": g.fallback_to_soft_boundary,
                    }
                )

        # Now run the full diagnose+feedback pipeline four times:
        #   (gop_method in {soft, forced}) x (surface_policy in {l1_only, all})
        l1_value = None
        if kind == "l2":
            l1_long = l1_names.get(cohort)
            if l1_long:
                try:
                    l1_value = L1(l1_long)
                except (ValueError, KeyError):
                    l1_value = None

        for gop_method in ("soft", "forced"):
            use_forced = gop_method == "forced" and kind == "l2" and bool(phoneme_alignment)
            try:
                diag = diagnose_utterance(
                    canonical_phonemes=canonical,
                    realized_phonemes=cached.phoneme_tokens,
                    realized_timestamps=timestamps,
                    canonical_pronunciation=prono,
                    rule_traces=traces,
                    realized_posteriors=cached.phoneme_posteriors,
                    logits=cached.logits,
                    emission_frames=cached.emission_frames,
                    vocab=vocab,
                    use_forced_boundary_gop=use_forced,
                    phoneme_alignment=phoneme_alignment if use_forced else None,
                )
            except Exception as e:
                # Don't let one bad row poison the run; log and continue.
                agg.diagnose_failures += 1
                if agg.diagnose_failures <= 5:
                    print(f"  [diag-fail] {uid}: {type(e).__name__}: {e}", flush=True)
                continue

            errors = diag.errors
            if l1_value is not None:
                try:
                    errors = attach_l1_signatures(diag.errors, l1_value)
                except Exception:
                    errors = diag.errors
            n_l1_matched = sum(
                1 for e in errors if getattr(e.tags, "l1_signature", None) is not None
            )

            for policy in ("l1_only", "all"):
                try:
                    fb = build_feedback(errors=errors, input_text=text, surface_policy=policy)
                except Exception:
                    continue
                agg.utt_records.append(
                    _PerUttRecord(
                        utt_id=uid,
                        kind=kind,
                        cohort=cohort,
                        n_messages=len(fb.messages),
                        n_l1_matched=n_l1_matched,
                        n_errors=len(diag.errors),
                        skipped_reason=diag.skipped_reason,
                        per=per,
                        gop_method=gop_method,
                        surface_policy=policy,
                    )
                )
                # For qualitative review: capture native+surfaced under all-policy soft-GOP
                if (
                    kind == "native"
                    and policy == "all"
                    and gop_method == "soft"
                    and len(fb.messages) > 0
                ):
                    agg.native_surfaced_samples.append(
                        {
                            "utt_id": uid,
                            "cohort": cohort,
                            "ortho": row.get("ortho", ""),
                            "prono_gold": row.get("prono", ""),
                            "canonical_phonemes": canonical,
                            "realized_phonemes": cached.phoneme_tokens,
                            "per": per,
                            "n_messages": len(fb.messages),
                            "messages": [
                                {
                                    "text": m.text,
                                    "error_form": getattr(m, "error_form", None),
                                    "error_domain": getattr(m, "error_domain", None),
                                    "l1_signature": getattr(m, "l1_signature", None),
                                    "phonological_process": getattr(
                                        m, "phonological_process", None
                                    ),
                                    "canonical": getattr(m, "canonical", None),
                                    "realized": getattr(m, "realized", None),
                                }
                                for m in fb.messages
                            ],
                        }
                    )

    return agg


@dataclass
class _Aggregator:
    utt_records: list[_PerUttRecord] = field(default_factory=list)
    gop_records: list[dict] = field(default_factory=list)
    native_surfaced_samples: list[dict] = field(default_factory=list)
    diagnose_failures: int = 0

    def write_outputs(self, out_root: Path, args: argparse.Namespace) -> None:
        # ---- 1. raw per-utt jsonl ----
        with (out_root / "per_utt.jsonl").open("w") as f:
            for r in self.utt_records:
                f.write(
                    json.dumps(
                        {
                            "utt_id": r.utt_id,
                            "kind": r.kind,
                            "cohort": r.cohort,
                            "n_messages": r.n_messages,
                            "n_l1_matched": r.n_l1_matched,
                            "n_errors": r.n_errors,
                            "skipped_reason": r.skipped_reason,
                            "per": r.per,
                            "gop_method": r.gop_method,
                            "surface_policy": r.surface_policy,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )

        # ---- 2. GOP distribution jsonl ----
        with (out_root / "gop_distribution.jsonl").open("w") as f:
            for d in self.gop_records:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")

        # ---- 3. native surfaced samples (max 100 for qualitative review) ----
        rng = random.Random(args.seed)
        if len(self.native_surfaced_samples) > 100:
            sampled = rng.sample(self.native_surfaced_samples, 100)
        else:
            sampled = list(self.native_surfaced_samples)
        with (out_root / "native_surfaced_sample100.jsonl").open("w") as f:
            for d in sampled:
                f.write(json.dumps(d, ensure_ascii=False) + "\n")
        print(
            f"[sample] wrote {len(sampled)} native-surfaced examples "
            f"(pool size = {len(self.native_surfaced_samples)})",
            flush=True,
        )

        # ---- 4. summary metrics ----
        summary = self._compute_summary(args)
        (out_root / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
        print(json.dumps(summary["headline"], ensure_ascii=False, indent=2))

    def _compute_summary(self, args: argparse.Namespace) -> dict:
        by_key: dict[tuple, list[_PerUttRecord]] = defaultdict(list)
        for r in self.utt_records:
            by_key[(r.kind, r.cohort, r.gop_method, r.surface_policy)].append(r)

        cells = []
        for key, recs in sorted(by_key.items()):
            n = len(recs)
            if n == 0:
                continue
            mean_msg = sum(r.n_messages for r in recs) / n
            silence = sum(1 for r in recs if r.n_messages == 0) / n
            any_msg = sum(1 for r in recs if r.n_messages > 0) / n
            mean_per = sum(r.per for r in recs) / n
            n_skipped = sum(1 for r in recs if r.skipped_reason is not None)
            cells.append(
                {
                    "kind": key[0],
                    "cohort": key[1],
                    "gop_method": key[2],
                    "surface_policy": key[3],
                    "n": n,
                    "mean_messages": round(mean_msg, 4),
                    "silence_rate": round(silence, 4),
                    "any_msg_rate": round(any_msg, 4),
                    "mean_per": round(mean_per, 4),
                    "n_skipped": n_skipped,
                }
            )

        # Headline numbers for the three-metric reframing.
        def _agg(predicate) -> dict:
            sel = [c for c in cells if predicate(c)]
            if not sel:
                return {}
            total_n = sum(c["n"] for c in sel)
            mean_msg = sum(c["mean_messages"] * c["n"] for c in sel) / total_n
            silence = sum(c["silence_rate"] * c["n"] for c in sel) / total_n
            any_msg = sum(c["any_msg_rate"] * c["n"] for c in sel) / total_n
            return {
                "n": total_n,
                "mean_messages": round(mean_msg, 4),
                "silence_rate": round(silence, 4),
                "any_msg_rate": round(any_msg, 4),
            }

        headline = {
            "native_surface_rate_all_soft": _agg(
                lambda c: (
                    c["kind"] == "native"
                    and c["surface_policy"] == "all"
                    and c["gop_method"] == "soft"
                )
            ),
            "native_surface_rate_l1only_soft": _agg(
                lambda c: (
                    c["kind"] == "native"
                    and c["surface_policy"] == "l1_only"
                    and c["gop_method"] == "soft"
                )
            ),
            "L2_recall_all_soft": _agg(
                lambda c: (
                    c["kind"] == "l2" and c["surface_policy"] == "all" and c["gop_method"] == "soft"
                )
            ),
            "L2_recall_l1only_soft": _agg(
                lambda c: (
                    c["kind"] == "l2"
                    and c["surface_policy"] == "l1_only"
                    and c["gop_method"] == "soft"
                )
            ),
            "native_surface_rate_all_forced": _agg(
                lambda c: (
                    c["kind"] == "native"
                    and c["surface_policy"] == "all"
                    and c["gop_method"] == "forced"
                )
            ),
            "L2_recall_all_forced": _agg(
                lambda c: (
                    c["kind"] == "l2"
                    and c["surface_policy"] == "all"
                    and c["gop_method"] == "forced"
                )
            ),
        }

        # GOP distribution stats (substitution method, by phoneme).
        gop_by_method = defaultdict(list)
        gop_by_phoneme_method = defaultdict(list)
        for d in self.gop_records:
            r = d["ratio"]
            if not math.isfinite(r):
                continue
            gop_by_method[(d["kind"], d["method"])].append(r)
            gop_by_phoneme_method[(d["kind"], d["method"], d["phoneme"])].append(r)

        gop_summary = {}
        for k, vals in gop_by_method.items():
            arr = np.asarray(vals)
            gop_summary[f"{k[0]}_{k[1]}"] = {
                "n": len(vals),
                "mean": float(arr.mean()),
                "median": float(np.median(arr)),
                "p25": float(np.percentile(arr, 25)),
                "p75": float(np.percentile(arr, 75)),
                "p90": float(np.percentile(arr, 90)),
                "p95": float(np.percentile(arr, 95)),
                "frac_above_0_75": float((arr > 0.75).mean()),
                "frac_above_1_0": float((arr > 1.0).mean()),
            }

        # Per-phoneme: rank top 10 phonemes by sample count in L2 soft.
        l2_phoneme_counts = Counter(
            d["phoneme"]
            for d in self.gop_records
            if d["kind"] == "l2" and d["method"] == "soft_boundary"
        )
        top10 = [p for p, _ in l2_phoneme_counts.most_common(10)]
        per_phoneme = {}
        for phon in top10:
            arr = np.asarray(gop_by_phoneme_method.get(("l2", "soft_boundary", phon), []))
            if len(arr) == 0:
                continue
            per_phoneme[phon] = {
                "n": len(arr),
                "median": float(np.median(arr)),
                "p75": float(np.percentile(arr, 75)),
                "p90": float(np.percentile(arr, 90)),
                "p95": float(np.percentile(arr, 95)),
                "frac_above_0_75": float((arr > 0.75).mean()),
            }

        return {
            "config": {
                "checkpoint": str(args.checkpoint),
                "l2_per_cohort": args.l2_per_cohort,
                "native_per_source": args.native_per_source,
                "seed": args.seed,
            },
            "headline": headline,
            "cells": cells,
            "gop_summary": gop_summary,
            "gop_per_phoneme_l2_soft_top10": per_phoneme,
            "diagnose_failures": self.diagnose_failures,
        }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--l2-per-cohort", type=int, default=1000)
    ap.add_argument("--native-per-source", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=2026_05_19)
    ap.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    ap.add_argument("--vocab", type=Path, default=NATIVE_VOCAB)
    ap.add_argument("--device", default=None)
    ap.add_argument(
        "--out-root",
        type=Path,
        default=DATA_REPO_AI / "outputs" / "gop-realogit-sweep-2026-05-19",
    )
    args = ap.parse_args()
    run_sweep(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
