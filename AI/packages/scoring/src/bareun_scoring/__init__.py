"""Alignment + scoring (CTC forced align + GOP-AF).

Inputs: canonical phoneme seq (from G2P) and user audio + CTC logits (from ASR).
Outputs: per-phoneme GOP scores, error events, per-phoneme timestamps.
"""

from bareun_scoring.alignment import AlignOp, align_phonemes
from bareun_scoring.confidence import (
    ForcedBoundaryGopAtOp,
    GopAtOp,
    SHORT_PHONEME_THRESHOLD_MS,
    compute_forced_boundary_gop,
    compute_substitution_gop,
)
from bareun_scoring.diagnosis import (
    DEFAULT_DISTORTION_SCORE,
    DiagnosedError,
    UtteranceDiagnosis,
    diagnose_utterance,
)
from bareun_scoring.error_events import alignment_to_events
from bareun_scoring.reading_performance import (
    ReadingPerformanceResult,
    WordEmission,
    detect_reading_performance,
)

__all__ = [
    "DEFAULT_DISTORTION_SCORE",
    "SHORT_PHONEME_THRESHOLD_MS",
    "AlignOp",
    "DiagnosedError",
    "ForcedBoundaryGopAtOp",
    "GopAtOp",
    "ReadingPerformanceResult",
    "UtteranceDiagnosis",
    "WordEmission",
    "align_phonemes",
    "alignment_to_events",
    "compute_forced_boundary_gop",
    "compute_substitution_gop",
    "detect_reading_performance",
    "diagnose_utterance",
]
