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
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from bareun_scoring.alignment import AlignOp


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


def _softmax_row(row: np.ndarray) -> np.ndarray:
    """Numerically-stable softmax over a single logit vector."""
    m = row.max()
    e = np.exp(row - m)
    return e / e.sum()


__all__ = ["GopAtOp", "compute_substitution_gop"]
