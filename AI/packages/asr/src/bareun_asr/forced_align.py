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

from bareun_common.logging_util import get_logger
from bareun_common.schemas import ForcedAlignSpan

logger = get_logger(__name__)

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
    except ImportError as e:
        # torchaudio missing — CPU-only env without optional dep. Logged once
        # at WARN so operators can see why DISTORTION gate is disabled, but
        # caller path is unaffected (returns None → scoring skips the gate).
        logger.warning(
            "forced_align skipped — torchaudio unavailable",
            exc_info=True,
            extra={
                "canonical_len": len(canonical_phonemes),
                "error_type": type(e).__name__,
                "reason": "torchaudio_import_failed",
            },
        )
        return None

    # Resolve canonical phonemes to token IDs.
    target_ids: list[int] = []
    for ph in canonical_phonemes:
        tid = vocab.get(ph)
        if tid is None:
            logger.warning(
                "forced_align skipped — canonical phoneme missing from vocab",
                extra={
                    "canonical_len": len(canonical_phonemes),
                    "missing_phoneme": ph,
                    "vocab_size": len(vocab),
                    "reason": "vocab_mismatch",
                },
            )
            return None
        target_ids.append(tid)

    T = logits.shape[0]
    N = len(target_ids)
    # CTC minimum: blank between every pair of tokens → T ≥ 2N − 1.
    if T < max(1, 2 * N - 1):
        logger.debug(
            "forced_align skipped — audio too short for CTC alignment",
            extra={
                "frames": int(T),
                "canonical_len": int(N),
                "min_frames_required": int(max(1, 2 * N - 1)),
                "reason": "frames_below_minimum",
            },
        )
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
    except Exception as e:
        # torchaudio internal failure (CUDA OOM, kernel error, etc.) — fall back
        # to phoneme-only diagnosis. Caller observes the same None contract but
        # the failure cause is now traceable.
        logger.warning(
            "forced_align failed — falling back to phoneme-only diagnosis",
            exc_info=True,
            extra={
                "canonical_len": int(N),
                "frames": int(T),
                "error_type": type(e).__name__,
                "reason": "torchaudio_runtime_error",
            },
        )
        return None

    if len(spans_for_batch0) != N:
        logger.warning(
            "forced_align returned mismatched span count",
            extra={
                "expected_spans": int(N),
                "got_spans": int(len(spans_for_batch0)),
                "frames": int(T),
                "reason": "span_count_mismatch",
            },
        )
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
