"""Phoneme sequence alignment (canonical vs realized).

The diagnosis tagger consumes the alignment output verbatim, so we keep
the data structure small and explicit:

    AlignOp(op, canon_idx, real_idx, canon, realized)
        op == "equal"       both indices set, canon == realized
        op == "substitute"  both indices set, canon != realized
        op == "delete"      canon set, real None  (canon present, missing in realized)
        op == "insert"      canon None, real set  (extra phoneme in realized)

Uses :func:`jiwer.process_words` under the hood to reuse the same
edit-distance machinery already exercised in :mod:`bareun_asr.metrics`.
That reuse is intentional: any alignment quirks (substitution chunks
with unequal lengths, etc.) match what PER reports for the same pair.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from jiwer import process_words

OpKind = Literal["equal", "substitute", "delete", "insert"]


@dataclass(frozen=True)
class AlignOp:
    op: OpKind
    canon_idx: int | None
    real_idx: int | None
    canon: str | None
    realized: str | None


def align_phonemes(canonical: list[str], realized: list[str]) -> list[AlignOp]:
    """Align two phoneme sequences via Levenshtein edit ops.

    Empty sequences are tolerated; if both are empty the result is ``[]``.
    Phoneme tokens are passed to jiwer as space-joined "sentences" so its
    word-level aligner operates per-phoneme.
    """
    if not canonical and not realized:
        return []
    # Empty side: jiwer rejects empty strings, and even with a sentinel
    # we'd have to filter it back out — easier to emit the trivial ops
    # directly.
    if not realized:
        return [AlignOp("delete", i, None, p, None) for i, p in enumerate(canonical)]
    if not canonical:
        return [AlignOp("insert", None, i, None, p) for i, p in enumerate(realized)]

    out = process_words([" ".join(canonical)], [" ".join(realized)])
    alignments = out.alignments[0]

    ops: list[AlignOp] = []
    for chunk in alignments:
        rs, re_ = chunk.ref_start_idx, chunk.ref_end_idx
        hs, he = chunk.hyp_start_idx, chunk.hyp_end_idx

        if chunk.type == "equal":
            for offset in range(re_ - rs):
                ci = rs + offset
                ri = hs + offset
                ops.append(AlignOp("equal", ci, ri, canonical[ci], realized[ri]))
        elif chunk.type == "substitute":
            ref_len = re_ - rs
            hyp_len = he - hs
            n = min(ref_len, hyp_len)
            for offset in range(n):
                ci = rs + offset
                ri = hs + offset
                ops.append(
                    AlignOp("substitute", ci, ri, canonical[ci], realized[ri])
                )
            # Excess on either side: jiwer pads sub chunks where it can,
            # but ref/hyp lengths can still differ. Spill into del/ins.
            for offset in range(n, ref_len):
                ci = rs + offset
                ops.append(AlignOp("delete", ci, None, canonical[ci], None))
            for offset in range(n, hyp_len):
                ri = hs + offset
                ops.append(AlignOp("insert", None, ri, None, realized[ri]))
        elif chunk.type == "delete":
            for offset in range(re_ - rs):
                ci = rs + offset
                ops.append(AlignOp("delete", ci, None, canonical[ci], None))
        elif chunk.type == "insert":
            for offset in range(he - hs):
                ri = hs + offset
                ops.append(AlignOp("insert", None, ri, None, realized[ri]))
        else:  # pragma: no cover — jiwer doesn't emit other types
            raise ValueError(f"unknown alignment chunk type: {chunk.type}")
    return ops


__all__ = ["AlignOp", "OpKind", "align_phonemes"]
