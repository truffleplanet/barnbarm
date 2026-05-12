"""CTC prefix beam search with optional n-gram LM rescoring.

Standard prefix beam search (Maas et al. 2014) over the CTC logits,
keeping separate blank/non-blank ending probabilities per prefix to
handle repeat tokens correctly. The decoder pulls in the
``PhonemeNgramLM`` from :mod:`bareun_asr.lm` when an ``lm`` is provided
and combines it with the acoustic score via two knobs:

  alpha — LM weight (0 disables LM rescoring entirely)
  beta  — length bonus per emitted token (counters LM's preference for
          short sequences)

Final beam score::

    score = log_acoustic + alpha * log_lm + beta * len(prefix)

The LM contributes via :meth:`PhonemeNgramLM.score`, which uses stupid
back-off — so ``alpha`` ranges roughly 0.3–2.0 in practice rather than
the 0.5–0.8 typical of proper KN-smoothed LMs.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from bareun_asr.lm import PhonemeNgramLM


LOG_ZERO = -1e30


def _logsumexp_pair(a: float, b: float) -> float:
    """Numerically stable log(exp(a) + exp(b))."""
    if a == LOG_ZERO:
        return b
    if b == LOG_ZERO:
        return a
    m = max(a, b)
    return m + math.log(math.exp(a - m) + math.exp(b - m))


@dataclass(frozen=True)
class BeamHypothesis:
    """One decoded hypothesis emitted by :func:`prefix_beam_search`."""

    tokens: tuple[int, ...]
    acoustic_log: float        # ln of sum(blank, non-blank ending probs)
    lm_log10: float            # cumulative LM log10-score (0 if no LM)
    score: float               # final combined score used to pick winner


def prefix_beam_search(
    logits: np.ndarray,
    *,
    blank_id: int,
    id2tok: dict[int, str],
    beam_width: int = 32,
    lm: PhonemeNgramLM | None = None,
    alpha: float = 0.0,
    beta: float = 0.0,
    log_input: bool = False,
    top_k: int | None = None,
) -> list[BeamHypothesis]:
    """Run prefix beam search over a single ``(T, V)`` logit matrix.

    Returns the top-``beam_width`` hypotheses sorted by combined score
    (descending). Caller usually wants ``[0]``.

    ``logits`` may be raw (call with ``log_input=False`` — the default;
    softmax + log applied internally) or already log-softmaxed
    (``log_input=True``). The internal pass is in natural-log space; LM
    scores stay in log10 space and are mixed in via the ``alpha`` weight.

    ``top_k`` (if set) prunes to the top-K vocabulary candidates per
    frame before expansion. Helps wall-time on long sequences without
    materially hurting accuracy for narrow-output models like phoneme
    CTC. None = consider all vocab entries each frame.
    """
    if logits.ndim != 2:
        raise ValueError(f"expected (T, V) logits, got shape {logits.shape}")

    T, V = logits.shape

    if log_input:
        log_probs = logits.astype(np.float64, copy=False)
    else:
        # Numerically stable log-softmax per frame.
        m = logits.max(axis=-1, keepdims=True)
        e = np.exp(logits.astype(np.float64) - m)
        log_probs = (logits.astype(np.float64) - m) - np.log(e.sum(axis=-1, keepdims=True))

    # Beam state: prefix tuple -> (log_pb, log_pnb, lm_log10)
    #   log_pb = log prob mass ending in blank
    #   log_pnb = log prob mass ending in a non-blank emission
    # lm_log10 is cumulative; cheaper to carry than re-score from scratch.
    beams: dict[tuple[int, ...], tuple[float, float, float]] = {
        (): (0.0, LOG_ZERO, 0.0)
    }

    ln10 = math.log(10.0)

    for t in range(T):
        frame = log_probs[t]
        if top_k is not None and top_k < V:
            # Top-K candidates at this frame (vocab indices)
            top_indices = np.argpartition(-frame, top_k)[:top_k]
            cand_ids = set(int(i) for i in top_indices) | {blank_id}
        else:
            cand_ids = set(range(V))

        new_beams: dict[tuple[int, ...], list[float]] = {}

        def merge(prefix: tuple[int, ...], pb: float, pnb: float, lm10: float) -> None:
            cur = new_beams.get(prefix)
            if cur is None:
                new_beams[prefix] = [pb, pnb, lm10]
                return
            cur[0] = _logsumexp_pair(cur[0], pb)
            cur[1] = _logsumexp_pair(cur[1], pnb)
            # LM cumulative score is path-independent for a given prefix
            # so we keep the existing one (already correct).

        for prefix, (log_pb, log_pnb, lm10) in beams.items():
            last = prefix[-1] if prefix else None
            for c in cand_ids:
                lp = float(frame[c])
                if c == blank_id:
                    # Stay on the same prefix; absorb blank.
                    new_pb = _logsumexp_pair(log_pb + lp, log_pnb + lp)
                    merge(prefix, new_pb, LOG_ZERO, lm10)
                elif c == last:
                    # Repeated token: two cases.
                    # 1) Stay on prefix (collapse into existing non-blank tail)
                    merge(prefix, LOG_ZERO, log_pnb + lp, lm10)
                    # 2) Genuinely emit again — only possible if previous mass
                    #    was in blank-ending state (CTC collapses adjacent dupes).
                    new_prefix = prefix + (c,)
                    new_pnb = log_pb + lp
                    new_lm10 = lm10
                    if lm is not None and alpha != 0.0:
                        ctx = [id2tok[i] for i in prefix]
                        tok = id2tok[c]
                        new_lm10 = lm10 + lm.score(ctx, tok)
                    merge(new_prefix, LOG_ZERO, new_pnb, new_lm10)
                else:
                    # New token: extend prefix from either blank- or
                    # non-blank-ending mass.
                    new_prefix = prefix + (c,)
                    new_pnb = _logsumexp_pair(log_pb + lp, log_pnb + lp)
                    new_lm10 = lm10
                    if lm is not None and alpha != 0.0:
                        ctx = [id2tok[i] for i in prefix]
                        tok = id2tok[c]
                        new_lm10 = lm10 + lm.score(ctx, tok)
                    merge(new_prefix, LOG_ZERO, new_pnb, new_lm10)

        # Prune to beam_width by combined score (acoustic + alpha * LM + beta * length).
        scored: list[tuple[tuple[int, ...], tuple[float, float, float], float]] = []
        for prefix, vals in new_beams.items():
            pb, pnb, lm10 = vals
            log_total = _logsumexp_pair(pb, pnb)
            combined = log_total + alpha * lm10 * ln10 + beta * len(prefix)
            scored.append((prefix, (pb, pnb, lm10), combined))

        scored.sort(key=lambda x: -x[2])
        beams = {prefix: vals for prefix, vals, _score in scored[:beam_width]}

    # Final ranking
    out: list[BeamHypothesis] = []
    for prefix, (pb, pnb, lm10) in beams.items():
        acoustic = _logsumexp_pair(pb, pnb)
        combined = acoustic + alpha * lm10 * ln10 + beta * len(prefix)
        out.append(
            BeamHypothesis(
                tokens=prefix,
                acoustic_log=acoustic,
                lm_log10=lm10,
                score=combined,
            )
        )
    out.sort(key=lambda h: -h.score)
    return out


def beam_decode(
    logits: np.ndarray,
    *,
    blank_id: int,
    id2tok: dict[int, str],
    beam_width: int = 32,
    lm: PhonemeNgramLM | None = None,
    alpha: float = 0.0,
    beta: float = 0.0,
    top_k: int | None = None,
) -> list[int]:
    """Convenience: prefix beam search and return only the best token ids."""
    hyps = prefix_beam_search(
        logits,
        blank_id=blank_id,
        id2tok=id2tok,
        beam_width=beam_width,
        lm=lm,
        alpha=alpha,
        beta=beta,
        top_k=top_k,
    )
    if not hyps:
        return []
    return list(hyps[0].tokens)
