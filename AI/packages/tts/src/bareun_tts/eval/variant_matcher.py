"""Match an ASR-transcribed TTS output to the best `PronunciationVariant`.

The evaluator accepts a case as "passed" if any variant is a close enough
match; per the protocol, we always return the *closest* variant's stats so
reports can split original vs allowed (원칙/허용) matches.
"""

from __future__ import annotations

from dataclasses import dataclass

from bareun_tts.eval.metrics import cer, per_jamo
from bareun_tts.eval_schemas import PronunciationVariant


@dataclass(frozen=True)
class MatchResult:
    matched_idx: int
    cer: float
    per_jamo: float
    is_principal: bool


def match_variant(asr_text: str, variants: list[PronunciationVariant]) -> MatchResult:
    """Pick the variant whose `pronunciation` has the lowest CER vs `asr_text`.

    Ties break toward the earliest variant in the list (typically the 원칙
    form, by our suite authoring convention). Raises ValueError if
    `variants` is empty — case schema forbids that, so this is defensive.
    """
    if not variants:
        raise ValueError("variants is empty — violates TTSTestCase schema")

    best_idx = 0
    best_cer = cer(variants[0].pronunciation, asr_text)
    for i, variant in enumerate(variants[1:], start=1):
        score = cer(variant.pronunciation, asr_text)
        if score < best_cer:
            best_idx = i
            best_cer = score

    matched = variants[best_idx]
    return MatchResult(
        matched_idx=best_idx,
        cer=best_cer,
        per_jamo=per_jamo(matched.pronunciation, asr_text),
        is_principal=matched.is_principal,
    )
