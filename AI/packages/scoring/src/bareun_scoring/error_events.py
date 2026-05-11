"""Convert phoneme alignment to :class:`PronErrorEvent` stream.

Time stamps come from the realized side (ASR output's
:class:`PhonemeTimestamp` list). For deletions there's no realized
phoneme to anchor on; we use the gap between the previous and next
realized phoneme as the time window. For insertions, we use the inserted
phoneme's own timestamp.
"""

from __future__ import annotations

from bareun_common.schemas import PhonemeTimestamp, PronErrorEvent

from bareun_scoring.alignment import AlignOp


def alignment_to_events(
    ops: list[AlignOp],
    realized_timestamps: list[PhonemeTimestamp],
) -> list[PronErrorEvent]:
    """Build the per-error event stream the FE/BE consumes.

    ``equal`` ops are skipped — they're correct phonemes and don't need
    an event. The remaining ops map 1:1 to events with type strings
    matching the existing :class:`PronErrorEvent` contract:
    ``"substitution" | "insertion" | "deletion"``.
    """
    if len(realized_timestamps) != sum(
        1 for op in ops if op.real_idx is not None
    ):
        # Defensive: alignment must agree with the timestamp list it was
        # built from. Cheap check that catches a whole class of caller bugs.
        raise ValueError(
            "realized_timestamps length doesn't match alignment realized side"
        )

    events: list[PronErrorEvent] = []
    for i, op in enumerate(ops):
        if op.op == "equal":
            continue

        # Resolve a (start, end) time window from the realized timestamps.
        if op.real_idx is not None:
            ts = realized_timestamps[op.real_idx]
            time = (ts.start, ts.end)
        else:
            # Deletion: bracket the gap between neighboring realized phonemes.
            prev = _prev_real_ts(ops, i, realized_timestamps)
            nxt = _next_real_ts(ops, i, realized_timestamps)
            if prev is not None and nxt is not None:
                time = (prev.end, nxt.start)
            elif prev is not None:
                time = (prev.end, prev.end)
            elif nxt is not None:
                time = (nxt.start, nxt.start)
            else:
                time = (0.0, 0.0)

        events.append(
            PronErrorEvent(
                type=_OP_TO_EVENT_TYPE[op.op],
                canonical=op.canon,
                realized=op.realized,
                time=time,
            )
        )
    return events


_OP_TO_EVENT_TYPE = {
    "substitute": "substitution",
    "insert": "insertion",
    "delete": "deletion",
}


def _prev_real_ts(
    ops: list[AlignOp], i: int, ts: list[PhonemeTimestamp]
) -> PhonemeTimestamp | None:
    for j in range(i - 1, -1, -1):
        ri = ops[j].real_idx
        if ri is not None:
            return ts[ri]
    return None


def _next_real_ts(
    ops: list[AlignOp], i: int, ts: list[PhonemeTimestamp]
) -> PhonemeTimestamp | None:
    for j in range(i + 1, len(ops)):
        ri = ops[j].real_idx
        if ri is not None:
            return ts[ri]
    return None


__all__ = ["alignment_to_events"]
