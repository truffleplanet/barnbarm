"""Phoneme-level evaluation metrics for CTC ASR outputs.

PER (Phoneme Error Rate) = WER applied to phoneme sequences.
Provides: overall PER, per-source / per-speaker breakdown, per-phoneme error
stats, substitution confusion matrix.

CTC greedy-decode helpers and ``SPECIAL_TOKENS`` live in
:mod:`bareun_asr.decoding` so the inference path can avoid the jiwer
dependency. They're re-exported here for backwards compatibility with
existing call sites and tests.

jiwer is used for edit-distance alignment.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from jiwer import process_words

from bareun_asr.decoding import (
    SPECIAL_TOKENS,
    ctc_greedy_decode,
    ctc_greedy_decode_with_frames,
    ids_to_phoneme_str,
)

__all__ = [
    "SPECIAL_TOKENS",
    "ctc_greedy_decode",
    "ctc_greedy_decode_with_frames",
    "ids_to_phoneme_str",
    "EvalRecord",
    "per",
    "per_by_group",
    "speaker_per_distribution",
    "per_phoneme_stats",
    "confusion_matrix",
    "summarize",
]


@dataclass(frozen=True)
class EvalRecord:
    """One per-utterance eval datum, ready for aggregation."""

    id: str
    ref_ids: tuple[int, ...]
    hyp_ids: tuple[int, ...]
    source: str
    speaker: str
    # Audio-quality bucket from Stage 1.5 diagnosis ('clean'/'mid'/'noisy').
    # Defaults to 'unknown' for callers that didn't join val_stats.jsonl
    # and for utts too short to estimate SNR.
    tier: str = "unknown"


def _safe_pair(ref: str, hyp: str) -> tuple[str, str]:
    # jiwer raises on empty strings; sentinel costs one substitution.
    return (ref or "<empty>", hyp or "<empty>")


def per(refs: Sequence[str], hyps: Sequence[str]) -> float:
    """Overall PER on a batch of phoneme sequence strings."""
    if not refs:
        return 0.0
    pairs = [_safe_pair(r, h) for r, h in zip(refs, hyps, strict=True)]
    refs_safe, hyps_safe = zip(*pairs, strict=True)
    return float(process_words(list(refs_safe), list(hyps_safe)).wer)


def _records_to_strings(
    records: Sequence[EvalRecord], id2tok: dict[int, str]
) -> tuple[list[str], list[str]]:
    refs = [ids_to_phoneme_str(r.ref_ids, id2tok) for r in records]
    hyps = [ids_to_phoneme_str(r.hyp_ids, id2tok) for r in records]
    return refs, hyps


def per_by_group(
    records: Sequence[EvalRecord],
    id2tok: dict[int, str],
    key: str | Callable[[EvalRecord], str],
) -> dict[str, float]:
    """PER computed separately per group.

    `key` may be an attribute name ('source', 'speaker', 'tier') or a
    callable returning the group label — the latter lets callers form
    composite labels like ``f"{r.source}:{r.tier}"`` without subclassing
    EvalRecord.
    """
    key_fn: Callable[[EvalRecord], str] = (
        key if callable(key) else (lambda r: getattr(r, key))
    )
    groups: dict[str, list[EvalRecord]] = defaultdict(list)
    for r in records:
        groups[key_fn(r)].append(r)
    out: dict[str, float] = {}
    for grp, recs in groups.items():
        refs, hyps = _records_to_strings(recs, id2tok)
        out[grp] = per(refs, hyps)
    return out


def speaker_per_distribution(
    records: Sequence[EvalRecord], id2tok: dict[int, str]
) -> dict[str, Any]:
    """Per-speaker PER + distribution stats (mean, p50, p95, worst-5).

    Used to detect tail-failure modes — does the model collapse on a
    particular speaker even though average PER looks fine?
    """
    by_spk = per_by_group(records, id2tok, "speaker")
    if not by_spk:
        return {}
    vals = np.array(list(by_spk.values()), dtype=np.float64)
    worst5 = sorted(by_spk.items(), key=lambda kv: -kv[1])[:5]
    return {
        "speaker_per_mean": float(vals.mean()),
        "speaker_per_p50": float(np.percentile(vals, 50)),
        "speaker_per_p95": float(np.percentile(vals, 95)),
        "speaker_per_worst5": worst5,
    }


def per_phoneme_stats(
    records: Sequence[EvalRecord], id2tok: dict[int, str]
) -> dict[str, dict[str, float | int]]:
    """Per-phoneme error breakdown.

    For each phoneme appearing in the reference, returns:
        count     — total occurrences in references
        sub_rate  — substitution rate
        del_rate  — deletion rate
        err_rate  — sub_rate + del_rate

    Insertions don't have a reference phoneme to attribute, so they're
    excluded here — see overall PER for the full picture.
    """
    refs, hyps = _records_to_strings(records, id2tok)
    pairs = [_safe_pair(r, h) for r, h in zip(refs, hyps, strict=True)]
    refs_safe, hyps_safe = zip(*pairs, strict=True)
    out_words = process_words(list(refs_safe), list(hyps_safe))

    counts: Counter[str] = Counter()
    subs: Counter[str] = Counter()
    dels: Counter[str] = Counter()

    for ref_words, _hyp_words, alignment in zip(
        out_words.references, out_words.hypotheses, out_words.alignments, strict=True
    ):
        for chunk in alignment:
            ref_chunk = ref_words[chunk.ref_start_idx : chunk.ref_end_idx]
            if chunk.type == "equal":
                for tok in ref_chunk:
                    counts[tok] += 1
            elif chunk.type == "substitute":
                for tok in ref_chunk:
                    counts[tok] += 1
                    subs[tok] += 1
            elif chunk.type == "delete":
                for tok in ref_chunk:
                    counts[tok] += 1
                    dels[tok] += 1
            # insert: no ref to attribute — skipped intentionally

    stats: dict[str, dict[str, float | int]] = {}
    for tok, c in counts.items():
        stats[tok] = {
            "count": c,
            "sub_rate": subs[tok] / c,
            "del_rate": dels[tok] / c,
            "err_rate": (subs[tok] + dels[tok]) / c,
        }
    return stats


def confusion_matrix(
    records: Sequence[EvalRecord], id2tok: dict[int, str]
) -> dict[tuple[str, str], int]:
    """Substitution counts as a sparse {(ref, hyp): count} dict.

    Sparse form (not dense ndarray) — vocab is ~36 phonemes but most pairs
    are zero. Caller can densify against a vocab list if needed.
    """
    refs, hyps = _records_to_strings(records, id2tok)
    pairs = [_safe_pair(r, h) for r, h in zip(refs, hyps, strict=True)]
    refs_safe, hyps_safe = zip(*pairs, strict=True)
    out = process_words(list(refs_safe), list(hyps_safe))

    confusion: Counter[tuple[str, str]] = Counter()
    for ref_words, hyp_words, alignment in zip(
        out.references, out.hypotheses, out.alignments, strict=True
    ):
        for chunk in alignment:
            if chunk.type != "substitute":
                continue
            ref_chunk = ref_words[chunk.ref_start_idx : chunk.ref_end_idx]
            hyp_chunk = hyp_words[chunk.hyp_start_idx : chunk.hyp_end_idx]
            # In substitute chunks ref/hyp lengths can differ; zip stops at
            # shorter. Excess on either side is folded into adjacent insert/
            # delete chunks by jiwer, so we don't lose information overall.
            for r, h in zip(ref_chunk, hyp_chunk, strict=False):
                confusion[(r, h)] += 1
    return dict(confusion)


def summarize(
    records: Sequence[EvalRecord], id2tok: dict[int, str]
) -> dict[str, Any]:
    """Single-call summary suitable for end-of-eval logging.

    Returns overall PER plus stratified breakdowns by source, by tier,
    and by source × tier. Stratified-eval is mandatory from Stage 2 on
    (see asr-stage1.5-preprocessing.md): seoul and zeroth_korean occupy
    disjoint quality regimes, so a single overall PER hides the effect.

    Skip per-phoneme / confusion matrix here (those are larger and intended
    for periodic dumps, not every eval step).
    """
    refs, hyps = _records_to_strings(records, id2tok)
    return {
        "per": per(refs, hyps),
        "per_by_source": per_by_group(records, id2tok, "source"),
        "per_by_tier": per_by_group(records, id2tok, "tier"),
        "per_by_source_tier": per_by_group(
            records, id2tok, lambda r: f"{r.source}:{r.tier}"
        ),
        **speaker_per_distribution(records, id2tok),
    }
