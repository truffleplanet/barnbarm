"""Shared utilities and I/O contracts for Bareun AI modules.

Sub-modules:
- ``schemas`` — inter-service Pydantic data contracts (LS0 frozen)
- ``logging_util`` — structured logging helpers (LS0 stub; import explicitly)
- ``taxonomy`` — error taxonomy enums
"""

from bareun_common.schemas import (
    ASRResult,
    DiagnosisTags,
    DrillPair,
    FeedbackMessage,
    FeedbackResult,
    G2PResult,
    GopScore,
    HighlightSpan,
    PhonemeTimestamp,
    PronErrorEvent,
    RuleTrace,
    ScoringResult,
    TTSRequest,
    TTSResult,
    WhisperRequest,
    WhisperResponse,
    WhisperSegment,
)
from bareun_common.taxonomy import (
    L1,
    PHONOLOGICAL_PROCESS_TO_STANDARD_RULES,
    TAXONOMY_VERSION,
    ConsonantSubdomain,
    ErrorDomain,
    ErrorForm,
    InsertionKind,
    L1Signature,
    OmissionPosition,
    PhonologicalProcess,
    ReadingPerformanceError,
    UtteranceType,
    VowelSubdomain,
)

__all__ = [
    "L1",
    "PHONOLOGICAL_PROCESS_TO_STANDARD_RULES",
    "TAXONOMY_VERSION",
    "ASRResult",
    "ConsonantSubdomain",
    "DiagnosisTags",
    "DrillPair",
    "ErrorDomain",
    "ErrorForm",
    "FeedbackMessage",
    "FeedbackResult",
    "G2PResult",
    "GopScore",
    "HighlightSpan",
    "InsertionKind",
    "L1Signature",
    "OmissionPosition",
    "PhonemeTimestamp",
    "PhonologicalProcess",
    "PronErrorEvent",
    "ReadingPerformanceError",
    "RuleTrace",
    "ScoringResult",
    "TTSRequest",
    "TTSResult",
    "UtteranceType",
    "VowelSubdomain",
    "WhisperRequest",
    "WhisperResponse",
    "WhisperSegment",
]
