"""GOP (Goodness Of Pronunciation) approximation tests.

Synthetic logits are constructed so we can predict the canonical /
realized posteriors exactly without running an ASR model. The vocab
below mirrors the production K-SAMPA layout but trimmed for clarity.
"""

from __future__ import annotations

import numpy as np
from bareun_common.schemas import PhonemeTimestamp
from bareun_scoring.alignment import align_phonemes
from bareun_scoring.confidence import compute_substitution_gop
from bareun_scoring.diagnosis import diagnose_utterance

# 5-token toy vocab; only the IDs matter for these tests.
VOCAB = {"k0": 0, "kk": 1, "kh": 2, "uu": 3, "ll": 4, "mm": 5, "ii": 6}


def _logits_with_top(top_logits: dict[str, float]) -> np.ndarray:
    """Build one (1, V) logit row with caller-specified per-phoneme logits.

    Phonemes not mentioned get a strongly-negative logit so their softmax
    contribution is negligible — keeps the assertions about canonical /
    realized posteriors clean.
    """
    row = np.full((len(VOCAB),), -10.0, dtype=np.float32)
    for ph, lg in top_logits.items():
        row[VOCAB[ph]] = lg
    return row[None, :]


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


def test_compute_gop_returns_only_substitution_ops():
    """GOP only makes sense for SUB ops; equal/insert/delete skipped."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    ops = align_phonemes(canon, real)
    # 5 frames, all logits favoring kh slightly over k0.
    logits = np.vstack(
        [
            _logits_with_top({"kh": 1.0, "k0": 0.5}),
            _logits_with_top({"uu": 5.0}),
            _logits_with_top({"ll": 5.0}),
            _logits_with_top({"mm": 5.0}),
            _logits_with_top({"ii": 5.0}),
        ]
    )
    frames = [0, 1, 2, 3, 4]
    gop = compute_substitution_gop(
        logits=logits, emission_frames=frames, alignment=ops, vocab=VOCAB
    )
    assert len(gop) == 1
    only = next(iter(gop.values()))
    # Logits 1.0 vs 0.5 → ratio = exp(0.5 - 1.0) = 0.6065
    assert abs(only.ratio - np.exp(-0.5)) < 1e-3


def test_high_gop_ratio_suppresses_substitution():
    """Canonical posterior nearly matches realized → ambiguous → suppress."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    # Both k0 and kh basically tied → ratio ≈ 0.95.
    logits = np.vstack(
        [
            _logits_with_top({"kh": 1.05, "k0": 1.0}),
            _logits_with_top({"uu": 5.0}),
            _logits_with_top({"ll": 5.0}),
            _logits_with_top({"mm": 5.0}),
            _logits_with_top({"ii": 5.0}),
        ]
    )
    frames = [0, 1, 2, 3, 4]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        # Pass high posterior so the simpler confidence gate doesn't fire
        # — we want the GOP gate to be the suppressor here.
        realized_posteriors=[0.95, 0.95, 0.95, 0.95, 0.95],
        logits=logits,
        emission_frames=frames,
        vocab=VOCAB,
    )
    assert diag.errors == []


def test_low_gop_ratio_keeps_substitution():
    """Realized clearly preferred → real categorical error → keep diagnosis."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    # kh dominates k0 (logit 4.0 vs -2.0 → ratio ≈ exp(-6) ≈ 0.0025).
    logits = np.vstack(
        [
            _logits_with_top({"kh": 4.0, "k0": -2.0}),
            _logits_with_top({"uu": 5.0}),
            _logits_with_top({"ll": 5.0}),
            _logits_with_top({"mm": 5.0}),
            _logits_with_top({"ii": 5.0}),
        ]
    )
    frames = [0, 1, 2, 3, 4]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=[0.95, 0.95, 0.95, 0.95, 0.95],
        logits=logits,
        emission_frames=frames,
        vocab=VOCAB,
    )
    assert len(diag.errors) == 1
    assert diag.errors[0].canonical_posterior is not None
    assert diag.errors[0].canonical_posterior < 0.05


def test_gop_threshold_overridable():
    """Caller can dial gate up/down per request."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    # Mid-range ratio ≈ 0.6 (logit 1.0 vs 0.5 → exp(-0.5)).
    logits = np.vstack(
        [
            _logits_with_top({"kh": 1.0, "k0": 0.5}),
            _logits_with_top({"uu": 5.0}),
            _logits_with_top({"ll": 5.0}),
            _logits_with_top({"mm": 5.0}),
            _logits_with_top({"ii": 5.0}),
        ]
    )
    frames = [0, 1, 2, 3, 4]

    # Tighter caller policy: lower the threshold below the test's ratio
    # (exp(-0.5)≈0.6065) so the gate fires.
    diag1 = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=[0.95] * 5,
        logits=logits,
        emission_frames=frames,
        vocab=VOCAB,
        max_gop_ratio_suppress=0.5,
    )
    assert diag1.errors == []

    # Strict — disable GOP gate (only ratios above 1.0 suppress, which
    # canonical/realized can't normally exceed) → diagnosis kept.
    diag2 = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=[0.95] * 5,
        logits=logits,
        emission_frames=frames,
        vocab=VOCAB,
        max_gop_ratio_suppress=1.5,
    )
    assert len(diag2.errors) == 1


def test_canonical_posterior_attached_when_gop_runs():
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    logits = np.vstack(
        [
            _logits_with_top({"kh": 4.0, "k0": -2.0}),
            _logits_with_top({"uu": 5.0}),
            _logits_with_top({"ll": 5.0}),
            _logits_with_top({"mm": 5.0}),
            _logits_with_top({"ii": 5.0}),
        ]
    )
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=[0.95] * 5,
        logits=logits,
        emission_frames=[0, 1, 2, 3, 4],
        vocab=VOCAB,
    )
    assert diag.errors[0].canonical_posterior is not None
    assert diag.errors[0].asr_posterior == 0.95


def test_no_gop_inputs_skips_gate_silently():
    """Backwards-compat: callers that don't pass logits/frames/vocab still work."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=[0.95] * 5,
    )
    assert len(diag.errors) == 1
    assert diag.errors[0].canonical_posterior is None
