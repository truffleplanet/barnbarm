"""End-to-end regression suite for the H2 hotfix
(``BE/Hotfix/feedback-zero-surface``).

Production observation (2026-05-19): pronunciation feedback was surfacing
0 messages even after the Track-C ``surface_policy="all"`` restore. The
proximate cause was a combination of:

  1. The utterance-level "high error rate" guard fired on heavy-accent L2
     utterances and wholesale-dropped every diagnosed error.
  2. ``attach_l1_signatures`` rebuilt ``DiagnosedError`` without carrying
     ``forced_align_score``, breaking the Track-1 DISTORTION path for any
     error that matched an L1 signature.

These tests pin the new behaviour so future sweeps cannot silently
re-introduce a feedback-zero regression:

  * ``test_high_error_rate_keeps_top_n_messages`` — heavy-accent ZH-style
    utterance with 8/10 errors must still surface a non-empty diagnosis.
  * ``test_attach_l1_signatures_preserves_forced_align_score`` — round-trip
    DiagnosedError → attach_l1_signatures → DiagnosedError keeps every
    field including ``forced_align_score``.
"""

from __future__ import annotations

import math

from bareun_common.schemas import PhonemeTimestamp
from bareun_common.taxonomy import (
    ErrorDomain,
    ErrorForm,
    L1,
    PhonologicalProcess,
    UtteranceType,
)
from bareun_feedback import attach_l1_signatures, build_feedback
from bareun_scoring.alignment import AlignOp
from bareun_scoring.diagnosis import (
    DiagnosedError,
    HIGH_ERROR_RATE_TOP_N,
    diagnose_utterance,
)


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


def test_high_error_rate_keeps_top_n_messages():
    """Heavy-accent L2 utterance — 8/10 phonemes diverge from canonical.

    Pre-hotfix this tripped the high_error_rate guard and the whole
    utterance was dropped (skipped_reason set, errors=[]). The H2
    hotfix retains the top-N highest-posterior errors so feedback is
    never wholesale-dropped just because the learner has a strong accent.
    """
    # "안녕하세요" canonical: [aa, nn, nn, yv, ng, hh, aa, s0, ee, yo] (10)
    canon = ["aa", "nn", "nn", "yv", "ng", "hh", "aa", "s0", "ee", "yo"]
    # 8 divergences — heavy ZH-style accent
    real = ["oo", "mm", "tt", "yo", "kk", "ph", "oo", "c0", "ii", "yu"]
    posts = [0.85] * len(real)

    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="안녕하세요",
        rule_traces=[],
        realized_posteriors=posts,
    )

    assert HIGH_ERROR_RATE_TOP_N > 0, (
        "test assumes the hotfix default truncation is enabled; if "
        "BAREUN_HIGH_ERROR_RATE_TOP_N=0 we deliberately drop everything"
    )
    # The hotfix retains at most HIGH_ERROR_RATE_TOP_N errors and clears
    # ``skipped_reason`` (truncation is not a skip).
    assert diag.skipped_reason is None
    assert 0 < len(diag.errors) <= HIGH_ERROR_RATE_TOP_N
    # Surface policy "all" must produce at least one feedback message.
    feedback = build_feedback(
        errors=diag.errors, input_text="안녕하세요", surface_policy="all"
    )
    assert len(feedback.messages) >= 1


def test_high_error_rate_truncation_picks_highest_posterior():
    """Truncation must keep the most confident errors, not arbitrary ones."""
    canon = ["aa", "nn", "nn", "yv", "ng", "hh", "aa", "s0", "ee", "yo"]
    real = ["oo", "mm", "tt", "yo", "kk", "ph", "oo", "c0", "ii", "yu"]
    # Varied posteriors — the top-5 should be 0.95, 0.93, 0.92, 0.91, 0.90.
    # We mark the first 5 as high-confidence and the last 3 as low-confidence
    # (still above DEFAULT_MIN_POSTERIOR=0.40 so they survive the per-op
    # confidence gate but would be dropped by the truncation).
    posts = [0.95, 0.93, 0.92, 0.91, 0.90, 0.60, 0.55, 0.45, 0.50, 0.60]

    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="안녕하세요",
        rule_traces=[],
        realized_posteriors=posts,
    )

    assert diag.skipped_reason is None
    assert len(diag.errors) <= HIGH_ERROR_RATE_TOP_N
    # Every retained error must have asr_posterior >= 0.85 (the threshold
    # at which our top-N starts in this fixture). Sanity check that the
    # ranking favoured the high-posterior side.
    for e in diag.errors:
        assert e.asr_posterior is not None
        assert e.asr_posterior >= 0.85, (
            f"truncation kept a low-posterior error {e.asr_posterior}"
        )


def test_short_canonical_still_short_circuits():
    """The hotfix must not regress the short-utterance guard."""
    diag = diagnose_utterance(
        canonical_phonemes=["aa", "nn"],
        realized_phonemes=["aa", "nn"],
        realized_timestamps=_ts(["aa", "nn"]),
        canonical_pronunciation="안",
        rule_traces=[],
    )
    assert diag.skipped_reason is not None
    assert "too short" in diag.skipped_reason


def test_attach_l1_signatures_preserves_forced_align_score():
    """Track-1 DISTORTION path requires forced_align_score to survive the
    L1 attach. Pre-hotfix this field was dropped, silently degrading
    DISTORTION detection on every L1-matched error.
    """
    tags = type(
        "_T", (), {}
    )  # placeholder, replaced below by real DiagnosisTags
    from bareun_common.schemas import DiagnosisTags

    # JA learner adding vowel epenthesis on a coda — JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE
    # matches on insert→vowel after a coda obstruent.
    tags = DiagnosisTags(
        utterance_type=UtteranceType.VALID_ATTEMPT,
        reading_performance=None,
        phonological_process=None,
        error_form=ErrorForm.INSERTION,
        error_domain=ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE,
        l1_signature=None,
        omission_position=None,
        insertion_kind=None,
        consonant_subdomain=None,
        vowel_subdomain=None,
    )
    op = AlignOp(op="insert", canon=None, realized="uu", canon_idx=None, real_idx=2)
    err = DiagnosedError(
        op=op,
        tags=tags,
        canonical_syllable_index=0,
        canonical_syllable_position=None,
        asr_posterior=0.8,
        canonical_posterior=None,
        forced_align_score=-2.0,  # below DEFAULT_DISTORTION_SCORE
    )

    out = attach_l1_signatures([err], L1.JA)
    assert len(out) == 1
    # forced_align_score MUST be preserved through the L1 attach.
    assert out[0].forced_align_score == -2.0
    # Ensure other fields are also preserved (no field accidentally cleared).
    assert out[0].asr_posterior == 0.8
    assert out[0].canonical_syllable_index == 0


def test_high_error_rate_top_n_zero_restores_legacy_behaviour():
    """Setting BAREUN_HIGH_ERROR_RATE_TOP_N=0 must restore the pre-hotfix
    wholesale-drop. This is the rollback path if the hotfix introduces
    a new false-positive surge."""
    canon = ["aa", "nn", "nn", "yv", "ng", "hh", "aa", "s0", "ee", "yo"]
    real = ["oo", "mm", "tt", "yo", "kk", "ph", "oo", "c0", "ii", "yu"]
    posts = [0.85] * len(real)

    # Pass top_n=0 via the env-emulated constant on the module to verify the
    # rollback branch still works. We patch by reading the module's runtime
    # value rather than re-importing — simpler than env-mocking.
    import bareun_scoring.diagnosis as diag_mod

    original = diag_mod.HIGH_ERROR_RATE_TOP_N
    diag_mod.HIGH_ERROR_RATE_TOP_N = 0
    try:
        diag = diagnose_utterance(
            canonical_phonemes=canon,
            realized_phonemes=real,
            realized_timestamps=_ts(real),
            canonical_pronunciation="안녕하세요",
            rule_traces=[],
            realized_posteriors=posts,
        )
    finally:
        diag_mod.HIGH_ERROR_RATE_TOP_N = original

    # Legacy: skipped_reason set, no errors.
    assert diag.skipped_reason is not None
    assert "high error rate" in diag.skipped_reason
    assert diag.errors == []


# Silence the import-only-for-side-effect lint warning.
_ = math
