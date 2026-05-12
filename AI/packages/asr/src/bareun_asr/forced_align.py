"""CTC forced alignment — canonical phoneme sequence → per-phoneme frame spans.

Uses ``torchaudio.functional.forced_align`` (available in torchaudio ≥ 2.1).
The result is passed to ``bareun_scoring.diagnose_utterance`` as
``forced_align_spans`` so it can detect DISTORTION without scoring needing
to import torchaudio.

Design note: forced alignment anchors every canonical phoneme to a frame
range regardless of what greedy CTC decode emitted. The span's mean
log-probability (``ForcedAlignSpan.score``) reveals whether the canonical
phoneme was acoustically present (score ≈ -0.3 to -0.7 for clean speech) or
only marginally so (score < -1.5 = likely distortion, not clean production).
"""

from __future__ import annotations

import numpy as np

from bareun_common.schemas import ForcedAlignSpan

# Span score below which forced alignment couldn't confidently place the
# canonical phoneme — the canonical was acoustically marginal / absent.
# Calibrated conservatively: native zeroth_korean medians around -0.5;
# L2 learner distortion audits clustered below -1.5.
FORCED_ALIGN_ABSENT_SCORE: float = -3.0


def ctc_forced_align(
    *,
    logits: np.ndarray,
    vocab: dict[str, int],
    canonical_phonemes: list[str],
    blank_id: int,
) -> list[ForcedAlignSpan] | None:
    """Align ``canonical_phonemes`` onto CTC ``logits`` (pre-softmax, T×V).

    Returns a list of :class:`~bareun_common.schemas.ForcedAlignSpan` with
    one entry per canonical phoneme, in order.  Returns ``None`` when:

    - torchaudio is unavailable (e.g. CPU-only env without it),
    - any canonical phoneme is missing from ``vocab``,
    - the audio is too short for CTC alignment (T < 2N − 1),
    - or torchaudio raises an internal error.

    Callers must treat ``None`` as "alignment unavailable, skip DISTORTION
    gate" — existing SUBSTITUTION / OMISSION / INSERTION logic is unaffected.
    """
    if not canonical_phonemes:
        return []

    try:
        import torch
        import torchaudio  # noqa: F401
    except ImportError:
        return None

    # Resolve canonical phonemes to token IDs.
    target_ids: list[int] = []
    for ph in canonical_phonemes:
        tid = vocab.get(ph)
        if tid is None:
            return None
        target_ids.append(tid)

    T = logits.shape[0]
    N = len(target_ids)
    # CTC minimum: blank between every pair of tokens → T ≥ 2N − 1.
    if T < max(1, 2 * N - 1):
        return None

    import torch

    # forced_align expects log-softmax.
    log_probs_np = logits - np.log(np.exp(logits - logits.max(axis=-1, keepdims=True)).sum(axis=-1, keepdims=True))  # stable log-softmax
    log_probs_t = torch.from_numpy(log_probs_np).unsqueeze(0).float()  # (1, T, V)
    targets_t = torch.tensor([target_ids], dtype=torch.int32)
    input_lengths = torch.tensor([T], dtype=torch.int32)
    target_lengths = torch.tensor([N], dtype=torch.int32)

    try:
        import torchaudio
        alignments, _ = torchaudio.functional.forced_align(
            log_probs_t, targets_t, input_lengths, target_lengths, blank=blank_id
        )
        spans_for_batch0 = alignments[0]  # list[TokenSpan] for the single item
    except Exception:
        return None

    if len(spans_for_batch0) != N:
        return None

    return [
        ForcedAlignSpan(
            phoneme=ph,
            start_frame=int(ts.start),
            end_frame=int(ts.end),
            score=float(ts.score),
        )
        for ph, ts in zip(canonical_phonemes, spans_for_batch0)
    ]


__all__ = ["FORCED_ALIGN_ABSENT_SCORE", "ForcedAlignSpan", "ctc_forced_align"]
