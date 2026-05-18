"""GOP-style confidence on substitution-aligned canonicals.

Given the raw (T, V) logits and per-emission frame indices from ASR plus
the alignment between canonical and realized phoneme sequences, computes
the canonical phoneme's posterior at the realized phoneme's emission
frame for every ``substitute`` op. The ratio canon/realized is a
GOP-style indicator:

    ratio ≈ 1.0 → ASR was nearly indifferent between canonical and
                  realized → likely a fine articulation distortion
                  rather than a categorical pronunciation error.
    ratio ≪ 1.0 → ASR strongly preferred realized → the learner really
                  did produce a different phoneme.

We deliberately don't run a full Viterbi forced alignment for v1.6:
greedy decode's emission frame is "good enough" for posterior lookup,
the failure modes (boundary effects on coda phonemes) bias toward
suppressing diagnoses (high apparent canonical posterior near a
boundary), which matches the project's false-positive-averse posture.

v1.7 adds :func:`compute_forced_boundary_gop`, an additive variant that
uses ground-truth phone timing from the AIHub pronunciation-track manifest
(``phoneme_alignment`` field). By aggregating canonical posteriors only
over the frames that actually belong to the target phoneme, it avoids the
soft-boundary contamination that makes :func:`compute_substitution_gop`
unreliable for short phonemes (< 40 ms ≈ 2 frames at 50 Hz, 4 frames at
100 Hz).

The two functions are **independent** — callers may use either or both.
:func:`compute_substitution_gop` is unchanged and serves as the
production default; :func:`compute_forced_boundary_gop` is opt-in via
``use_forced_boundary_gop=True`` in :func:`bareun_scoring.diagnose_utterance`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Union

import numpy as np

from bareun_scoring.alignment import AlignOp

# Minimum phoneme duration (ms) below which soft-boundary contamination
# is most severe. Used in :func:`compute_forced_boundary_gop` to flag
# short-phoneme cases in the returned dataclass.
SHORT_PHONEME_THRESHOLD_MS: int = 40


@dataclass(frozen=True)
class GopAtOp:
    """Per-op GOP-style confidence scores.

    Attached to a substitute op (``align_index`` indexes into the parent
    alignment list). ``canonical_posterior`` is computed at the realized
    phoneme's emission frame. ``realized_posterior`` matches what ASR
    already published in :attr:`bareun_common.schemas.ASRResult.phoneme_posteriors`
    — duplicated here for caller convenience.
    """

    align_index: int
    canonical_posterior: float
    realized_posterior: float

    @property
    def ratio(self) -> float:
        """canonical / realized. Approaches 1 when ASR was indifferent."""
        if self.realized_posterior <= 0.0:
            return float("inf")
        return self.canonical_posterior / self.realized_posterior


@dataclass(frozen=True)
class ForcedBoundaryGopAtOp:
    """Per-op GOP scores computed over a ground-truth forced-alignment span.

    Unlike :class:`GopAtOp` (single emission frame, soft-boundary), this
    variant averages the canonical phoneme's posterior across every frame
    in the alignment span ``[start_frame, end_frame)``.  For short phonemes
    (< ``SHORT_PHONEME_THRESHOLD_MS`` ms) this eliminates contamination from
    adjacent phoneme frames that otherwise inflate the apparent canonical
    posterior.

    Attributes
    ----------
    align_index:
        Index into the parent alignment list (same as :class:`GopAtOp`).
    canonical_posterior:
        Mean softmax probability of the canonical phoneme token across all
        frames in the forced-alignment span. Range [0, 1].
    realized_posterior:
        Mean softmax probability of the realized phoneme token across the
        same frame span.
    n_frames:
        Number of frames in the span; 0 when the span was empty / out of
        range (fallback path).
    duration_ms:
        Duration of the forced-alignment span in milliseconds.
    is_short_phoneme:
        True when ``duration_ms < SHORT_PHONEME_THRESHOLD_MS`` (40 ms).
        Short phonemes are where this function provides the most benefit
        over :func:`compute_substitution_gop`.
    fallback_to_soft_boundary:
        True when the forced-alignment span was empty or out of range and
        the function fell back to the single-frame soft-boundary estimate.
        Callers should treat this value as equivalent to :class:`GopAtOp`.
    """

    align_index: int
    canonical_posterior: float
    realized_posterior: float
    n_frames: int
    duration_ms: int
    is_short_phoneme: bool
    fallback_to_soft_boundary: bool

    @property
    def ratio(self) -> float:
        """canonical / realized. Approaches 1 when ASR was indifferent."""
        if self.realized_posterior <= 0.0:
            return float("inf")
        return self.canonical_posterior / self.realized_posterior


def compute_substitution_gop(
    *,
    logits: np.ndarray,
    emission_frames: list[int],
    alignment: list[AlignOp],
    vocab: dict[str, int],
) -> dict[int, GopAtOp]:
    """For every substitute op in ``alignment``, look up canonical posterior
    at the realized side's emission frame and return a {align_index: GopAtOp} map.

    Insertion / deletion / equal ops are skipped — only substitutions
    have a (canonical, realized) pair on the same frame to compare.

    Parameters
    ----------
    logits:
        (T, V) raw logits from ASR. Pre-softmax.
    emission_frames:
        Frame indices of each ``alignment`` op's realized side, length
        equal to the number of realized phonemes (i.e. number of ops
        with non-None ``real_idx``). Sourced from
        :attr:`bareun_asr.TranscribeOutput.emission_frames`.
    alignment:
        Phoneme-level alignment from :func:`bareun_scoring.align_phonemes`.
    vocab:
        Phoneme str → token id mapping (the same vocab.json the
        recognizer was loaded with).
    """
    if logits.ndim != 2:
        raise ValueError(f"expected (T, V) logits, got shape {logits.shape}")

    # Map real_idx → frame_idx (skip ops without a realized side).
    real_to_frame = {
        op.real_idx: emission_frames[op.real_idx]
        for op in alignment
        if op.real_idx is not None and op.real_idx < len(emission_frames)
    }

    out: dict[int, GopAtOp] = {}
    for ai, op in enumerate(alignment):
        if op.op != "substitute":
            continue
        if op.canon is None or op.realized is None or op.real_idx is None:
            continue
        canon_id = vocab.get(op.canon)
        real_id = vocab.get(op.realized)
        if canon_id is None or real_id is None:
            # Phoneme isn't in the vocab — likely a vocab/version mismatch.
            # Skip silently rather than fabricate confidence.
            continue
        frame = real_to_frame.get(op.real_idx)
        if frame is None:
            continue
        post = _softmax_row(logits[frame])
        out[ai] = GopAtOp(
            align_index=ai,
            canonical_posterior=float(post[canon_id]),
            realized_posterior=float(post[real_id]),
        )
    return out


def compute_forced_boundary_gop(
    *,
    logits: np.ndarray,
    alignment: list[AlignOp],
    vocab: dict[str, int],
    phoneme_alignment: list[Union[dict, object]],
    frame_rate_hz: float = 50.0,
    emission_frames: list[int] | None = None,
) -> dict[int, ForcedBoundaryGopAtOp]:
    """GOP variant that averages canonical posterior over a ground-truth span.

    Uses the ``phoneme_alignment`` timing field from the AIHub pronunciation
    manifest to restrict posterior aggregation to the frames that actually
    belong to each canonical phoneme.  This eliminates soft-boundary
    contamination — the main failure mode of :func:`compute_substitution_gop`
    on short phonemes (< 40 ms ≈ 2-4 frames).

    Only ``substitute`` ops are processed; insertions, deletions, and equal
    ops are skipped for the same reason as :func:`compute_substitution_gop`.

    Parameters
    ----------
    logits:
        (T, V) raw logits from ASR. Pre-softmax. Same array as used by
        :func:`compute_substitution_gop`.
    alignment:
        Phoneme-level alignment from :func:`bareun_scoring.align_phonemes`.
    vocab:
        Phoneme str → token id mapping.
    phoneme_alignment:
        Ground-truth phoneme timing list, aligned with the *canonical*
        phoneme sequence. Each element must expose ``phoneme``, ``start_ms``,
        and ``end_ms`` attributes or the corresponding dict keys.  Length
        must equal the number of canonical phonemes.  Typically sourced
        from ``manifest_pronunciation.v1.jsonl`` ``phoneme_alignment`` field.
    frame_rate_hz:
        CTC frame rate in Hz (default 50 Hz = 20 ms/frame). Used to convert
        ms timestamps to frame indices. wav2vec2-large with a stride-20 ms
        window outputs at 50 Hz; adjust for other models.
    emission_frames:
        Optional fallback: per-realized-phoneme emission frame list.  When
        the forced-alignment span is empty or out-of-bounds, the function
        falls back to the single-frame estimate from ``emission_frames``
        (if provided). When ``emission_frames`` is also None, the op is
        skipped.

    Returns
    -------
    dict mapping ``align_index → ForcedBoundaryGopAtOp`` for each
    ``substitute`` op that could be scored.

    Notes
    -----
    * The function is **additive** — :func:`compute_substitution_gop` is
      never called internally; the two functions are independent.
    * ``phoneme_alignment`` elements with ``start_ms == end_ms`` (zero-width
      spans) are treated as empty and trigger the fallback path.
    * Frames at the exact end_ms boundary are excluded (half-open
      ``[start_frame, end_frame)`` convention) to avoid double-counting
      when consecutive spans are contiguous.
    """
    if logits.ndim != 2:
        raise ValueError(f"expected (T, V) logits, got shape {logits.shape}")

    n_frames, _ = logits.shape

    # Normalise phoneme_alignment elements to (phoneme, start_ms, end_ms).
    def _span(item: Union[dict, object]) -> tuple[str, int, int]:
        if isinstance(item, dict):
            return item["phoneme"], int(item["start_ms"]), int(item["end_ms"])
        return item.phoneme, int(item.start_ms), int(item.end_ms)  # type: ignore[union-attr]

    spans = [_span(s) for s in phoneme_alignment]

    # Build canon_idx → (start_ms, end_ms) lookup.
    span_by_canon: dict[int, tuple[int, int]] = {
        i: (s_ms, e_ms) for i, (_, s_ms, e_ms) in enumerate(spans)
    }

    # Optional single-frame fallback from emission_frames.
    real_to_frame: dict[int, int] = {}
    if emission_frames is not None:
        real_to_frame = {
            op.real_idx: emission_frames[op.real_idx]
            for op in alignment
            if op.real_idx is not None and op.real_idx < len(emission_frames)
        }

    out: dict[int, ForcedBoundaryGopAtOp] = {}
    for ai, op in enumerate(alignment):
        if op.op != "substitute":
            continue
        if op.canon is None or op.realized is None or op.real_idx is None:
            continue
        if op.canon_idx is None:
            continue
        canon_id = vocab.get(op.canon)
        real_id = vocab.get(op.realized)
        if canon_id is None or real_id is None:
            continue

        span = span_by_canon.get(op.canon_idx)
        if span is None:
            # canon_idx out of range: phoneme_alignment length mismatch.
            continue

        start_ms, end_ms = span
        duration_ms = end_ms - start_ms
        is_short = duration_ms < SHORT_PHONEME_THRESHOLD_MS

        # Convert ms boundaries to frame indices (half-open).
        # frame_idx = floor(time_ms / (1000 / frame_rate_hz))
        ms_per_frame = 1000.0 / frame_rate_hz
        start_frame = int(start_ms / ms_per_frame)
        # ceil ensures we include the frame containing end_ms.
        import math as _math
        end_frame_excl = _math.ceil(end_ms / ms_per_frame)

        # Clamp to valid range.
        start_frame = max(0, min(start_frame, n_frames))
        end_frame_excl = max(start_frame, min(end_frame_excl, n_frames))

        if start_frame >= end_frame_excl:
            # Empty span — try single-frame fallback.
            fallback_frame = real_to_frame.get(op.real_idx)
            if fallback_frame is None or fallback_frame >= n_frames:
                continue
            post = _softmax_row(logits[fallback_frame])
            out[ai] = ForcedBoundaryGopAtOp(
                align_index=ai,
                canonical_posterior=float(post[canon_id]),
                realized_posterior=float(post[real_id]),
                n_frames=0,
                duration_ms=duration_ms,
                is_short_phoneme=is_short,
                fallback_to_soft_boundary=True,
            )
            continue

        # Average softmax posteriors across the forced-alignment span.
        span_logits = logits[start_frame:end_frame_excl]  # (K, V)
        # Compute softmax per row, then average canonical/realized cols.
        # Vectorised for efficiency: stable softmax over axis=1.
        max_v = span_logits.max(axis=1, keepdims=True)
        exp_v = np.exp(span_logits - max_v)
        post_mat = exp_v / exp_v.sum(axis=1, keepdims=True)  # (K, V)

        canon_post_mean = float(post_mat[:, canon_id].mean())
        real_post_mean = float(post_mat[:, real_id].mean())
        n_k = end_frame_excl - start_frame

        out[ai] = ForcedBoundaryGopAtOp(
            align_index=ai,
            canonical_posterior=canon_post_mean,
            realized_posterior=real_post_mean,
            n_frames=n_k,
            duration_ms=duration_ms,
            is_short_phoneme=is_short,
            fallback_to_soft_boundary=False,
        )

    return out


def _softmax_row(row: np.ndarray) -> np.ndarray:
    """Numerically-stable softmax over a single logit vector."""
    m = row.max()
    e = np.exp(row - m)
    return e / e.sum()


__all__ = [
    "GopAtOp",
    "ForcedBoundaryGopAtOp",
    "SHORT_PHONEME_THRESHOLD_MS",
    "compute_substitution_gop",
    "compute_forced_boundary_gop",
]
