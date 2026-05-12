"""L1 feedback engine.

Inputs: (L1, canonical_phoneme, realized_phoneme) tuples, plus G2P rule traces.
Outputs: Korean feedback messages, UI highlight spans, practice drill pairs.

v1 ships the L1 signature matcher (Part II-C of the diagnosis taxonomy);
message templates / highlight assembly / drill pairs are the next milestone.
"""

from bareun_feedback.builder import SurfacePolicy, build_feedback
from bareun_feedback.l1_signatures import (
    PATTERNS,
    L1Pattern,
    attach_l1_signatures,
    match_l1_signature,
)

__all__ = [
    "L1Pattern",
    "PATTERNS",
    "SurfacePolicy",
    "attach_l1_signatures",
    "build_feedback",
    "match_l1_signature",
]
