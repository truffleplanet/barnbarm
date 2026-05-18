"""Shared eval/regression core for the WS6 golden manifest.

Used by both ``diagnose_e2e.py`` (single-config baseline) and
``sweep_thresholds.py`` (matrix over min_posterior × surface_policy).

The expensive step is the wav2vec forward pass; we cache the per-utterance
ASR output(s) so the threshold sweep runs hundreds of (cheap) diagnoses
over the same logits without ever touching the GPU again.

Cache layout
------------
``AI/data/golden/cache/<utt_id>.npz`` holds the dense state needed to
re-run :func:`bareun_scoring.diagnose_utterance`:

  - ``logits`` — (T, V) pre-softmax matrix (float32, NaN-safe)
  - ``emission_frames`` — int32 vector of length len(phoneme_tokens)
  - ``phoneme_posteriors`` — float32 vector, same length
  - ``phoneme_tokens`` — utf-8 ndarray (object) of K-SAMPA tokens
  - ``timestamps_start`` / ``timestamps_end`` — float32 vectors
  - meta as a JSON sidecar ``<utt_id>.json`` (sample_rate, vocab_version,
    audio path, etc.). Kept human-readable so cache audits are easy.

The cache key is the utterance ``id``; we don't hash the audio because
the golden manifest is curated and its ids are stable. If the audio
changes, drop the cache file or pass ``--rebuild-cache``.

The diagnose path uses the cached ``logits`` to recompute GOP exactly
the way ``PhonemeRecognizer.transcribe_full`` would, so cached vs.
fresh runs are bit-for-bit identical.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from bareun_common.logging_util import get_logger

logger = get_logger(__name__)

REPO_AI = Path(__file__).resolve().parents[1]
GOLDEN_DIR = REPO_AI / "data" / "golden"
GOLDEN_MANIFEST = GOLDEN_DIR / "manifest.jsonl"
GOLDEN_CACHE = GOLDEN_DIR / "cache"

# Default vocab/checkpoint — overridable via env or CLI for callers.
DEFAULT_VOCAB = (
    REPO_AI / "data" / "dataset_build" / "artifacts" / "combined" / "vocab.json"
)
DEFAULT_CHECKPOINT_HINTS = [
    REPO_AI / "outputs" / "2026-05-08" / "09-10-41" / "checkpoints" / "checkpoint-49075",
    REPO_AI / "outputs" / "2026-05-07" / "15-47-25" / "checkpoints" / "checkpoint-49075",
    REPO_AI / "outputs" / "2026-05-07" / "10-51-08" / "checkpoints" / "checkpoint-49075",
]


def resolve_default_checkpoint() -> Path:
    for p in DEFAULT_CHECKPOINT_HINTS:
        if p.exists():
            return p
    raise SystemExit(
        "no default ASR checkpoint found — pass --checkpoint explicitly. "
        f"tried: {DEFAULT_CHECKPOINT_HINTS}"
    )


# ---------------------------------------------------------------------------
# Cache layer
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CachedASR:
    """Per-utterance dense ASR state, reloaded once and reused by diagnosis."""

    logits: np.ndarray  # (T, V) pre-softmax float32
    emission_frames: list[int]
    phoneme_tokens: list[str]
    phoneme_posteriors: list[float]
    timestamps_start: np.ndarray  # seconds
    timestamps_end: np.ndarray  # seconds
    sample_rate: int
    vocab_version: str
    audio_path: str


def _load_resampled(path: str, target_sr: int) -> np.ndarray:
    """Load and resample audio to target_sr.

    Accepts both absolute filesystem paths (VI cohort, v2/v3) and zip URIs
    (``zip://<abs>!/<inner>``) emitted by the cn_jp speech manifest (v3 cnjp).
    For zip URIs the entry is read into BytesIO before handing it to soundfile,
    matching the pattern used in collect_vi_diagnoses.py.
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


def _cache_files(utt_id: str) -> tuple[Path, Path]:
    return GOLDEN_CACHE / f"{utt_id}.npz", GOLDEN_CACHE / f"{utt_id}.json"


def cache_path_for(utt_id: str) -> Path:
    """Return the .npz cache path for an utterance id (for tests/diag)."""
    return GOLDEN_CACHE / f"{utt_id}.npz"


def load_cached_asr(utt_id: str) -> CachedASR | None:
    npz_path, meta_path = _cache_files(utt_id)
    if not npz_path.exists() or not meta_path.exists():
        return None
    # ``allow_pickle=False`` for safety — phoneme tokens / metadata live
    # in the JSON sidecar so the npz can stay a plain numeric blob.
    data = np.load(npz_path, allow_pickle=False)
    meta = json.loads(meta_path.read_text())
    return CachedASR(
        logits=data["logits"].astype(np.float32, copy=False),
        emission_frames=[int(x) for x in data["emission_frames"].tolist()],
        phoneme_tokens=list(meta["phoneme_tokens"]),
        phoneme_posteriors=[float(x) for x in data["phoneme_posteriors"].tolist()],
        timestamps_start=data["timestamps_start"].astype(np.float32, copy=False),
        timestamps_end=data["timestamps_end"].astype(np.float32, copy=False),
        sample_rate=int(meta["sample_rate"]),
        vocab_version=str(meta["vocab_version"]),
        audio_path=str(meta["audio_path"]),
    )


def save_cached_asr(utt_id: str, c: CachedASR) -> None:
    GOLDEN_CACHE.mkdir(parents=True, exist_ok=True)
    npz_path, meta_path = _cache_files(utt_id)
    # Numeric tensors → npz (allow_pickle=False), variable-length token
    # strings → JSON sidecar so we can keep the npz pickle-free.
    np.savez(
        npz_path,
        logits=c.logits,
        emission_frames=np.asarray(c.emission_frames, dtype=np.int32),
        phoneme_posteriors=np.asarray(c.phoneme_posteriors, dtype=np.float32),
        timestamps_start=c.timestamps_start.astype(np.float32, copy=False),
        timestamps_end=c.timestamps_end.astype(np.float32, copy=False),
    )
    meta_path.write_text(
        json.dumps(
            {
                "sample_rate": c.sample_rate,
                "vocab_version": c.vocab_version,
                "audio_path": c.audio_path,
                "phoneme_tokens": list(c.phoneme_tokens),
            },
            ensure_ascii=False,
        )
    )


def build_or_load_cache(
    manifest_rows: list[dict],
    *,
    recognizer,
    rebuild: bool = False,
) -> tuple[dict[str, CachedASR], dict[str, float]]:
    """Run wav2vec forward once per utterance; reuse cached output otherwise.

    Returns
    -------
    cache, timing where ``timing`` reports wall-clock spent on hits/misses.
    """
    GOLDEN_CACHE.mkdir(parents=True, exist_ok=True)
    cache: dict[str, CachedASR] = {}
    hit_t = 0.0
    miss_t = 0.0
    n_hit = 0
    n_miss = 0
    for r in manifest_rows:
        utt_id = r["id"]
        if not rebuild:
            t0 = time.time()
            cached = load_cached_asr(utt_id)
            hit_t += time.time() - t0
            if cached is not None:
                cache[utt_id] = cached
                n_hit += 1
                continue
        t0 = time.time()
        audio = _load_resampled(r["audio_path"], target_sr=recognizer.sample_rate)
        out = recognizer.transcribe_full(audio, sample_rate=recognizer.sample_rate)
        miss_t += time.time() - t0
        n_miss += 1
        cached = CachedASR(
            logits=out.logits.astype(np.float32, copy=False),
            emission_frames=list(out.emission_frames),
            phoneme_tokens=list(out.result.phoneme_tokens),
            phoneme_posteriors=list(out.result.phoneme_posteriors),
            timestamps_start=np.asarray(
                [t.start for t in out.result.timestamps], dtype=np.float32
            ),
            timestamps_end=np.asarray(
                [t.end for t in out.result.timestamps], dtype=np.float32
            ),
            sample_rate=int(recognizer.sample_rate),
            vocab_version=str(out.result.vocab_version),
            audio_path=str(r["audio_path"]),
        )
        save_cached_asr(utt_id, cached)
        cache[utt_id] = cached
    return cache, {
        "hits": float(n_hit),
        "misses": float(n_miss),
        "hit_seconds": hit_t,
        "miss_seconds": miss_t,
    }


# ---------------------------------------------------------------------------
# Diagnosis layer
# ---------------------------------------------------------------------------


@dataclass
class DiagnosedRow:
    """One row of the per-utterance metric matrix."""

    id: str
    learner_profile: str
    source: str
    expected_error_categories: list[str]

    canonical_text: str
    canonical_pronunciation: str
    canonical_phonemes: list[str]
    realized_phonemes: list[str]

    asr_recognized_tokens: list[str]  # raw model output, K-SAMPA
    asr_recognized_nonempty: bool

    skipped_reason: str | None
    n_errors: int
    n_l1_matched: int
    n_surfaced: int  # surfaced FeedbackMessage count
    has_empty_feedback: bool
    user_pronunciation_unclear: bool  # legacy "(불명확)" simulation flag

    wer: float  # word-level error rate on `canonical_text`
    per: float  # phoneme-level error rate on K-SAMPA seq

    feedback_messages: list[dict[str, Any]]
    errors_summary: list[dict[str, Any]]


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


def diagnose_one_cached(
    row: dict,
    cached: CachedASR,
    *,
    vocab: dict[str, int],
    min_posterior: float,
    surface_policy: str,
    l1_override: str | None = None,
    max_len_deviation: float = 0.5,
    max_error_rate: float = 0.30,
) -> DiagnosedRow:
    """Run G2P → diagnose_utterance → feedback using cached ASR state.

    No GPU / no model — all CPU on already-computed logits + tokens.
    """
    from bareun_common.schemas import PhonemeTimestamp
    from bareun_common.taxonomy import L1
    from bareun_feedback import attach_l1_signatures, build_feedback
    from bareun_g2p import hangul_to_ksampa, to_g2p_result
    from bareun_scoring import diagnose_utterance

    canonical_text = row["canonical_text"]
    g2p_out = to_g2p_result(canonical_text)
    canonical_phonemes = hangul_to_ksampa(g2p_out.pronunciation)

    timestamps = [
        PhonemeTimestamp(
            phoneme=tok,
            start=float(cached.timestamps_start[i]),
            end=float(cached.timestamps_end[i]),
        )
        for i, tok in enumerate(cached.phoneme_tokens)
    ]

    diag = diagnose_utterance(
        canonical_phonemes=canonical_phonemes,
        realized_phonemes=cached.phoneme_tokens,
        realized_timestamps=timestamps,
        canonical_pronunciation=g2p_out.pronunciation,
        rule_traces=g2p_out.rule_traces,
        realized_posteriors=cached.phoneme_posteriors,
        logits=cached.logits,
        emission_frames=cached.emission_frames,
        vocab=vocab,
        min_posterior=min_posterior,
        max_len_deviation=max_len_deviation,
        max_error_rate=max_error_rate,
    )

    # Choose L1 to attach signatures: caller override > manifest's learner_profile.
    profile = row.get("learner_profile", "native")
    if l1_override is not None:
        l1_value = l1_override
    elif profile.startswith("L2:"):
        l1_value = profile.split(":", 1)[1]
    else:
        l1_value = None

    enriched = diag.errors
    if l1_value:
        try:
            enriched = attach_l1_signatures(diag.errors, L1(_l1_to_taxonomy_value(l1_value)))
        except (ValueError, KeyError) as e:
            # Unknown L1 code → keep raw errors (no L1 signatures attached).
            # WARN with sample id so operators can spot manifests with
            # unexpected learner_profile values.
            logger.warning(
                "attach_l1_signatures failed — unknown L1, using raw errors",
                exc_info=True,
                extra={
                    "sample_id": row.get("id"),
                    "l1_value": l1_value,
                    "error_type": type(e).__name__,
                },
            )
            enriched = diag.errors

    feedback = build_feedback(
        errors=enriched,
        input_text=canonical_text,
        surface_policy=surface_policy,
    )

    # Metric: legacy "(불명확)" simulation — the BE adapter (today) renders
    # this when ASR length devaition > 50% or error rate > 30%, i.e.
    # exactly the conditions where ``skipped_reason`` fires.
    user_unclear = bool(diag.skipped_reason)

    # WER over canonical text words; PER over K-SAMPA seq.
    canon_words = canonical_text.split()
    # Whisper-free WER: use canonical canonical_pronunciation chars as a
    # rough proxy. We're only checking *recognized_text non-empty* here as
    # a baseline — WS2 will rebuild a hangul recognized_text from K-SAMPA.
    realized_words = canon_words  # placeholder; we don't have a hangul reconstruction yet
    wer = 0.0  # WS2 absent — recorded as 0 baseline
    canon_phons = canonical_phonemes
    real_phons = cached.phoneme_tokens
    per = (
        _levenshtein(canon_phons, real_phons) / max(1, len(canon_phons))
        if canon_phons
        else 0.0
    )

    n_l1_matched = sum(
        1 for e in enriched if getattr(e.tags, "l1_signature", None) is not None
    )

    return DiagnosedRow(
        id=row["id"],
        learner_profile=profile,
        source=row.get("source", "unknown"),
        expected_error_categories=list(row.get("expected_error_categories", [])),
        canonical_text=canonical_text,
        canonical_pronunciation=g2p_out.pronunciation,
        canonical_phonemes=canonical_phonemes,
        realized_phonemes=list(cached.phoneme_tokens),
        asr_recognized_tokens=list(cached.phoneme_tokens),
        asr_recognized_nonempty=bool(cached.phoneme_tokens),
        skipped_reason=diag.skipped_reason,
        n_errors=len(enriched),
        n_l1_matched=n_l1_matched,
        n_surfaced=len(feedback.messages),
        has_empty_feedback=len(feedback.messages) == 0,
        user_pronunciation_unclear=user_unclear,
        wer=wer,
        per=per,
        feedback_messages=[
            {"text": m.text, "severity": m.severity} for m in feedback.messages
        ],
        errors_summary=[
            {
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
                "canon": e.op.canon,
                "realized": e.op.realized,
                "asr_post": e.asr_posterior,
            }
            for e in enriched
        ],
    )


def _l1_to_taxonomy_value(code: str) -> str:
    """Map AIHub l1_code (ZH/JA/VI) to taxonomy L1 *value* (CHINA/JAPAN/VIETNAM)."""
    return {"ZH": "CHINA", "JA": "JAPAN", "VI": "VIETNAM"}.get(code, code)


# ---------------------------------------------------------------------------
# Aggregation / reporting
# ---------------------------------------------------------------------------


@dataclass
class MetricBlock:
    """Aggregated metrics over a slice of DiagnosedRow."""

    n: int = 0
    n_skipped: int = 0
    n_with_errors: int = 0
    sum_errors: int = 0
    sum_l1_matched: int = 0
    sum_surfaced: int = 0
    n_empty_feedback: int = 0
    n_unclear: int = 0
    n_recognized_nonempty: int = 0
    sum_per: float = 0.0

    def add(self, r: DiagnosedRow) -> None:
        self.n += 1
        if r.skipped_reason:
            self.n_skipped += 1
        if r.n_errors > 0:
            self.n_with_errors += 1
        self.sum_errors += r.n_errors
        self.sum_l1_matched += r.n_l1_matched
        self.sum_surfaced += r.n_surfaced
        if r.has_empty_feedback:
            self.n_empty_feedback += 1
        if r.user_pronunciation_unclear:
            self.n_unclear += 1
        if r.asr_recognized_nonempty:
            self.n_recognized_nonempty += 1
        self.sum_per += r.per

    def as_dict(self) -> dict[str, float]:
        n = max(1, self.n)
        return {
            "n": self.n,
            "unclear_rate": self.n_unclear / n,
            "empty_feedback_rate": self.n_empty_feedback / n,
            "avg_surfaced_per_utt": self.sum_surfaced / n,
            "l1_match_rate": self.sum_l1_matched / max(1, self.sum_errors),
            "n_total_errors": self.sum_errors,
            "skipped_rate": self.n_skipped / n,
            "recognized_text_nonempty_rate": self.n_recognized_nonempty / n,
            "avg_per": self.sum_per / n,
        }


def aggregate(rows: Iterable[DiagnosedRow]) -> dict[str, dict[str, float]]:
    """Slice metrics by learner_profile + overall."""
    overall = MetricBlock()
    by_profile: dict[str, MetricBlock] = defaultdict(MetricBlock)
    for r in rows:
        overall.add(r)
        by_profile[r.learner_profile].add(r)
    out = {"overall": overall.as_dict()}
    for k, v in by_profile.items():
        out[k] = v.as_dict()
    return out


def format_table(metrics: dict[str, dict[str, float]]) -> str:
    """Pretty markdown table — rows = slices, cols = key metrics."""
    cols = [
        ("n", "{:>3.0f}"),
        ("unclear_rate", "{:>6.1%}"),
        ("empty_feedback_rate", "{:>6.1%}"),
        ("avg_surfaced_per_utt", "{:>6.2f}"),
        ("l1_match_rate", "{:>6.1%}"),
        ("skipped_rate", "{:>6.1%}"),
        ("avg_per", "{:>6.1%}"),
        ("recognized_text_nonempty_rate", "{:>6.1%}"),
    ]
    header = "| slice | " + " | ".join(c[0] for c in cols) + " |"
    sep = "|" + "|".join(["---"] * (len(cols) + 1)) + "|"
    out_lines = [header, sep]
    # Stable order: overall first, then by L1.
    order = ["overall", "native", "L2:ZH", "L2:JA", "L2:VI"]
    for k in order:
        if k not in metrics:
            continue
        m = metrics[k]
        cells = [k]
        for col, fmt in cols:
            v = m.get(col, 0)
            cells.append(fmt.format(v if v is not None else 0))
        out_lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(out_lines)


# ---------------------------------------------------------------------------
# Manifest IO
# ---------------------------------------------------------------------------


def load_manifest(path: Path = GOLDEN_MANIFEST) -> list[dict]:
    rows: list[dict] = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


__all__ = [
    "CachedASR",
    "DiagnosedRow",
    "MetricBlock",
    "aggregate",
    "build_or_load_cache",
    "diagnose_one_cached",
    "format_table",
    "load_cached_asr",
    "load_manifest",
    "resolve_default_checkpoint",
    "save_cached_asr",
    "GOLDEN_CACHE",
    "GOLDEN_DIR",
    "GOLDEN_MANIFEST",
    "DEFAULT_VOCAB",
]
