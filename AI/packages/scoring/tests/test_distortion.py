"""DISTORTION form (ErrorForm.DISTORTION) detection via forced-alignment spans.

All tests inject pre-computed ForcedAlignSpan objects directly — no torchaudio
required.  Two detection paths:
  (a) "equal" alignment op + span.score < threshold → DISTORTION
  (b) "substitute" op suppressed by GOP ratio + span.score < threshold → DISTORTION
"""

from __future__ import annotations

from bareun_common.schemas import ForcedAlignSpan, PhonemeTimestamp
from bareun_common.taxonomy import ErrorForm
from bareun_scoring.diagnosis import DEFAULT_DISTORTION_SCORE, diagnose_utterance


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


def _span(ph: str, score: float, idx: int = 0) -> ForcedAlignSpan:
    return ForcedAlignSpan(phoneme=ph, start_frame=idx * 10, end_frame=(idx + 1) * 10, score=score)


# ---------------------------------------------------------------------------
# Path (a): "equal" op with low forced-align score → DISTORTION
# ---------------------------------------------------------------------------


def test_equal_op_low_score_tagged_distortion():
    """Greedy decode agreed with canonical but acoustic quality was poor."""
    canon = ["k0", "aa", "ll"]
    real = ["k0", "aa", "ll"]  # all equal
    spans = [
        _span("k0", score=-0.4, idx=0),   # clean
        _span("aa", score=-0.5, idx=1),   # clean
        _span("ll", score=-1.8, idx=2),   # distorted — below threshold
    ]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="갈",
        rule_traces=[],
        forced_align_spans=spans,
    )
    # One DISTORTION error for the degraded ㄹ coda.
    assert len(diag.errors) == 1
    err = diag.errors[0]
    assert err.tags.error_form == ErrorForm.DISTORTION
    assert err.op.canon == "ll"
    assert err.forced_align_score is not None and abs(err.forced_align_score - (-1.8)) < 1e-6


def test_equal_op_good_score_not_distortion():
    """All phonemes acoustically clean → no errors even with forced align."""
    canon = ["k0", "aa", "ll"]
    real = ["k0", "aa", "ll"]
    spans = [_span(ph, score=-0.5, idx=i) for i, ph in enumerate(canon)]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="갈",
        rule_traces=[],
        forced_align_spans=spans,
    )
    assert diag.errors == []


def test_no_forced_align_spans_still_no_distortion():
    """When forced_align_spans is None, equal ops are silently ignored (legacy)."""
    canon = ["k0", "aa", "ll"]
    real = ["k0", "aa", "ll"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="갈",
        rule_traces=[],
        forced_align_spans=None,
    )
    assert diag.errors == []


# ---------------------------------------------------------------------------
# Path (b): suppressed substitute (high GOP ratio) + low canonical span score
# ---------------------------------------------------------------------------


def test_suppressed_substitute_with_low_span_tagged_distortion():
    """GOP ratio ≥ threshold (was going to be suppressed) + low span → DISTORTION."""
    import numpy as np

    # Canon: k0, aa, nn — real: kk, aa, nn (k0→kk with high GOP ratio).
    # Must be ≥ 3 phonemes to clear the utterance-length guard.
    canon = ["k0", "aa", "nn"]
    real = ["kk", "aa", "nn"]
    # Vocab: k0→0, kk→1, aa→2, nn→3, <pad>→4
    T, V = 10, 5
    vocab = {"k0": 0, "kk": 1, "aa": 2, "nn": 3, "<pad>": 4}

    logits = np.full((T, V), -5.0, dtype=np.float32)
    # Frame 0: k0 and kk nearly equal (GOP ratio ≈ 1.0) → substitute suppressed
    logits[0, vocab["k0"]] = 1.0
    logits[0, vocab["kk"]] = 1.05
    logits[4, vocab["aa"]] = 3.0
    logits[7, vocab["nn"]] = 3.0

    posteriors = [0.7, 0.9, 0.9]  # all above min_posterior gate
    spans = [
        _span("k0", score=-1.9, idx=0),   # canonical k0 span: distorted (below −1.5)
        _span("aa", score=-0.4, idx=4),
        _span("nn", score=-0.4, idx=7),
    ]

    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="깐",
        rule_traces=[],
        realized_posteriors=posteriors,
        logits=logits,
        emission_frames=[0, 4, 7],
        vocab=vocab,
        forced_align_spans=spans,
    )
    # k0→kk substitute was suppressed by GOP; DISTORTION fires via path (b)
    distortion_errors = [e for e in diag.errors if e.tags.error_form == ErrorForm.DISTORTION]
    assert len(distortion_errors) == 1
    assert distortion_errors[0].op.canon == "k0"
    assert distortion_errors[0].forced_align_score < DEFAULT_DISTORTION_SCORE


def test_suppressed_substitute_with_good_span_stays_suppressed():
    """GOP ratio ≥ threshold + good canonical span → suppress entirely (not DISTORTION)."""
    import numpy as np

    canon = ["k0", "aa", "nn"]
    real = ["kk", "aa", "nn"]
    T, V = 10, 5
    vocab = {"k0": 0, "kk": 1, "aa": 2, "nn": 3, "<pad>": 4}

    logits = np.full((T, V), -5.0, dtype=np.float32)
    logits[0, vocab["k0"]] = 1.0
    logits[0, vocab["kk"]] = 1.05
    logits[4, vocab["aa"]] = 3.0
    logits[7, vocab["nn"]] = 3.0

    posteriors = [0.7, 0.9, 0.9]
    spans = [
        _span("k0", score=-0.5, idx=0),   # canonical k0 span: clean → no DISTORTION
        _span("aa", score=-0.4, idx=4),
        _span("nn", score=-0.4, idx=7),
    ]

    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="깐",
        rule_traces=[],
        realized_posteriors=posteriors,
        logits=logits,
        emission_frames=[0, 4, 7],
        vocab=vocab,
        forced_align_spans=spans,
    )
    assert all(e.tags.error_form != ErrorForm.DISTORTION for e in diag.errors)


# ---------------------------------------------------------------------------
# Threshold override
# ---------------------------------------------------------------------------


def test_custom_distortion_threshold():
    """Caller can tighten the threshold; only very-low-score spans fire."""
    canon = ["k0", "aa", "ll"]
    real = ["k0", "aa", "ll"]
    spans = [
        _span("k0", score=-0.4, idx=0),
        _span("aa", score=-0.5, idx=1),
        _span("ll", score=-1.6, idx=2),   # above a tighter threshold of -2.0
    ]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="갈",
        rule_traces=[],
        forced_align_spans=spans,
        distortion_score=-2.0,  # tighter — -1.6 won't fire
    )
    assert diag.errors == []


# ---------------------------------------------------------------------------
# Mixed: some distortion, some real substitution in the same utterance
# ---------------------------------------------------------------------------


def test_mixed_distortion_and_substitution():
    """Utterance with one distortion and one genuine substitution."""
    # canon: t0, aa, nn  real: t0, oo, nn
    # aa→oo is a vowel substitution; t0 is distorted (equal op, low span)
    canon = ["t0", "aa", "nn"]
    real = ["t0", "oo", "nn"]
    spans = [
        _span("t0", score=-1.7, idx=0),   # distorted onset
        _span("aa", score=-0.5, idx=1),   # canonical vowel span (for substitute op)
        _span("nn", score=-0.4, idx=2),
    ]

    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="단",
        rule_traces=[],
        forced_align_spans=spans,
    )
    forms = {e.tags.error_form for e in diag.errors}
    assert ErrorForm.DISTORTION in forms
    assert ErrorForm.SUBSTITUTION in forms


