"""Track-W (2026-05-19) — foreignness signal layer tests.

Validates the LOW_CONFIDENCE_ARTICULATION + ConfidenceBand machinery that
turns Track-U's "posterior gap = foreign-accent signal" observation into a
production signal:

  - ``classify_confidence_band`` maps realized posteriors to the four bands
    using Track-U's cutoffs (0.95 / 0.70 / 0.50).
  - ``diagnose_utterance`` on a canonical-matched utterance emits one
    ``LOW_CONFIDENCE_ARTICULATION`` per low-posterior position, capped per
    band so a heavy-accent utt doesn't drown the learner in soft hints.
  - Substitution + low-confidence coexist; substitution surfaces and the
    low-confidence signal is added as a soft complement.

See AI/docs/eval/foreignness-signal-2026-05-19.md for the underlying analysis.
"""

from __future__ import annotations

from bareun_common.schemas import PhonemeTimestamp
from bareun_common.taxonomy import (
    ConfidenceBand,
    ErrorDomain,
    ErrorForm,
)

from bareun_scoring.diagnosis import (
    DEFAULT_CONFIDENCE_HIGH_POST,
    DEFAULT_CONFIDENCE_LOW_POST,
    DEFAULT_CONFIDENCE_VERY_LOW_POST,
    classify_confidence_band,
    diagnose_utterance,
)


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


# ---------- classify_confidence_band ----------


def test_classify_confidence_band_boundary_values():
    """Cutoff boundaries should fall in the higher band (inclusive lower)."""
    assert classify_confidence_band(0.99) == ConfidenceBand.HIGH
    assert classify_confidence_band(DEFAULT_CONFIDENCE_HIGH_POST) == ConfidenceBand.HIGH
    assert (
        classify_confidence_band(DEFAULT_CONFIDENCE_HIGH_POST - 1e-9)
        == ConfidenceBand.MEDIUM
    )
    assert classify_confidence_band(0.80) == ConfidenceBand.MEDIUM
    assert classify_confidence_band(DEFAULT_CONFIDENCE_LOW_POST) == ConfidenceBand.MEDIUM
    assert (
        classify_confidence_band(DEFAULT_CONFIDENCE_LOW_POST - 1e-9)
        == ConfidenceBand.LOW
    )
    assert classify_confidence_band(0.55) == ConfidenceBand.LOW
    assert (
        classify_confidence_band(DEFAULT_CONFIDENCE_VERY_LOW_POST) == ConfidenceBand.LOW
    )
    assert (
        classify_confidence_band(DEFAULT_CONFIDENCE_VERY_LOW_POST - 1e-9)
        == ConfidenceBand.VERY_LOW
    )
    assert classify_confidence_band(0.30) == ConfidenceBand.VERY_LOW


def test_classify_confidence_band_none_passes_through():
    """Legacy callers without posteriors should get None back."""
    assert classify_confidence_band(None) is None


# ---------- diagnose_utterance: LOW_CONFIDENCE_ARTICULATION emit ----------


def test_low_confidence_emits_on_equal_op_with_low_posterior():
    """Canonical was matched at every position but one position has a LOW
    posterior — surface that position as LOW_CONFIDENCE_ARTICULATION."""
    canon = ["t0", "aa", "ll", "k0", "ii"]
    real = list(canon)
    # Position 2 (ll) is in the LOW band (0.55).
    posts = [0.99, 0.99, 0.55, 0.99, 0.99]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달기",
        rule_traces=[],
        realized_posteriors=posts,
    )
    low_conf = [
        e
        for e in diag.errors
        if e.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    ]
    assert len(low_conf) == 1
    e = low_conf[0]
    assert e.tags.confidence_band == ConfidenceBand.LOW
    assert e.op.canon == "ll"
    assert e.op.op == "equal"
    assert e.tags.error_form is None  # no edit, just a confidence signal
    assert e.asr_posterior == 0.55


def test_very_low_posterior_emits_very_low_band():
    """Below 0.5 → VERY_LOW (foreign-only signal regime)."""
    canon = ["t0", "aa", "ll"]
    real = list(canon)
    posts = [0.99, 0.99, 0.30]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
        realized_posteriors=posts,
    )
    low_conf = [
        e
        for e in diag.errors
        if e.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    ]
    assert len(low_conf) == 1
    assert low_conf[0].tags.confidence_band == ConfidenceBand.VERY_LOW


def test_high_posterior_does_not_emit_low_confidence():
    """Native-style realization → no LOW_CONFIDENCE signal."""
    canon = ["t0", "aa", "ll"]
    real = list(canon)
    posts = [0.99, 0.99, 0.99]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
        realized_posteriors=posts,
    )
    assert diag.errors == []


def test_medium_band_does_not_surface_low_confidence():
    """0.85 sits in MEDIUM — close-to-native realization. No surface."""
    canon = ["t0", "aa", "ll"]
    real = list(canon)
    posts = [0.85, 0.85, 0.85]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
        realized_posteriors=posts,
    )
    low_conf = [
        e
        for e in diag.errors
        if e.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    ]
    assert low_conf == []


def test_low_confidence_caps_apply_within_band():
    """Many LOW-band positions in one utt → keep only the most extreme
    ``max_low_confidence_per_utt`` (defaults to 3)."""
    canon = ["k0", "uu", "ng", "mm", "uu", "ll"]
    real = list(canon)
    # Five positions below the LOW threshold — all should be candidates.
    posts = [0.55, 0.60, 0.65, 0.68, 0.55, 0.62]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="국물",
        rule_traces=[],
        realized_posteriors=posts,
        max_low_confidence_per_utt=2,
        max_very_low_confidence_per_utt=0,
    )
    low_conf = [
        e
        for e in diag.errors
        if e.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    ]
    # Cap = 2 → only the two lowest posteriors survive (0.55 and 0.55 at
    # canon idx 0 and idx 4). Order-preserved in alignment order.
    assert len(low_conf) == 2
    chosen_posts = sorted(e.asr_posterior for e in low_conf)
    assert chosen_posts == [0.55, 0.55]


def test_low_confidence_disabled_when_cap_is_zero():
    """Setting both caps to 0 turns off LOW_CONFIDENCE surfacing entirely."""
    canon = ["t0", "aa", "ll"]
    real = list(canon)
    posts = [0.30, 0.55, 0.65]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
        realized_posteriors=posts,
        max_low_confidence_per_utt=0,
        max_very_low_confidence_per_utt=0,
    )
    low_conf = [
        e
        for e in diag.errors
        if e.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    ]
    assert low_conf == []


def test_substitution_and_low_confidence_coexist():
    """A substitution + a LOW posterior on a different position → both
    surface; substitution stays first, low-confidence is appended."""
    canon = ["t0", "aa", "ll", "k0", "ii"]
    # Position 0 substituted (t0→p0), position 2 (ll) is canonical-matched
    # but with a LOW posterior.
    real = ["p0", "aa", "ll", "k0", "ii"]
    posts = [0.95, 0.99, 0.55, 0.99, 0.99]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달기",
        rule_traces=[],
        realized_posteriors=posts,
    )
    subs = [e for e in diag.errors if e.tags.error_form == ErrorForm.SUBSTITUTION]
    low_conf = [
        e
        for e in diag.errors
        if e.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    ]
    assert len(subs) == 1
    assert len(low_conf) == 1
    # Substitution must appear before the low-confidence signal so the
    # learner sees actionable items first.
    sub_idx = diag.errors.index(subs[0])
    lc_idx = diag.errors.index(low_conf[0])
    assert sub_idx < lc_idx


def test_confidence_band_populated_on_non_low_confidence_errors():
    """Every DiagnosedError carries its band so downstream consumers can
    reason about ASR uncertainty even on substitution / process diagnoses."""
    canon = ["t0", "aa", "ll", "k0", "ii"]
    real = ["p0", "aa", "ll", "k0", "ii"]
    posts = [0.95, 0.99, 0.99, 0.99, 0.99]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달기",
        rule_traces=[],
        realized_posteriors=posts,
    )
    subs = [e for e in diag.errors if e.tags.error_form == ErrorForm.SUBSTITUTION]
    assert subs
    assert subs[0].tags.confidence_band == ConfidenceBand.HIGH
