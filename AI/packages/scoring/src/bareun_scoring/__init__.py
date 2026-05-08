"""Alignment + scoring (CTC forced align + GOP-AF).

Inputs: canonical phoneme seq (from G2P) and user audio + CTC logits (from ASR).
Outputs: per-phoneme GOP scores, error events, per-phoneme timestamps.
"""

from bareun_scoring.alignment import AlignOp, align_phonemes
from bareun_scoring.diagnosis import (
    DiagnosedError,
    UtteranceDiagnosis,
    diagnose_utterance,
)
from bareun_scoring.error_events import alignment_to_events

__all__ = [
    "AlignOp",
    "DiagnosedError",
    "UtteranceDiagnosis",
    "align_phonemes",
    "alignment_to_events",
    "diagnose_utterance",
]
