"""Unit tests for compute_forced_boundary_gop (forced-boundary GOP variant).

Synthetic logits are constructed so the canonical / realized posteriors are
predictable without running a real ASR model.  Tests cover:

1. Basic functionality — correct span-averaged posteriors for a substitute op
2. Short phoneme (< 40 ms) flag
3. Empty / zero-width span → fallback to single-frame soft-boundary estimate
4. Out-of-range phoneme_alignment entry → fallback behaviour
5. Phoneme not in vocab → gracefully skipped
6. Equal / insert / delete ops not scored (only substitute)
7. Multi-frame span averaging — mean over K frames matches manual computation
8. dict-based phoneme_alignment (manifest format)
9. Object-based phoneme_alignment (Pydantic / dataclass)
10. diagnose_utterance integration — use_forced_boundary_gop=True toggle
11. diagnose_utterance default (use_forced_boundary_gop=False) is unchanged
12. Regression: compute_substitution_gop still works unchanged after new code
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pytest
from bareun_common.schemas import ForcedAlignSpan, PhonemeTimestamp
from bareun_scoring.alignment import AlignOp, align_phonemes
from bareun_scoring.confidence import (
    SHORT_PHONEME_THRESHOLD_MS,
    ForcedBoundaryGopAtOp,
    compute_forced_boundary_gop,
    compute_substitution_gop,
)
from bareun_scoring.diagnosis import diagnose_utterance

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Compact 6-token toy vocab — IDs are the only thing that matters here.
VOCAB = {"k0": 0, "kk": 1, "kh": 2, "uu": 3, "ll": 4, "mm": 5, "ii": 6}

FRAME_RATE_HZ = 50.0  # 20 ms/frame — same as production wav2vec2-large


def _logits(top: dict[str, float], n_frames: int = 1) -> np.ndarray:
    """(n_frames, V) logit array, all frames identical."""
    row = np.full(len(VOCAB), -10.0, dtype=np.float32)
    for ph, lg in top.items():
        row[VOCAB[ph]] = lg
    return np.tile(row, (n_frames, 1))


def _softmax(row: np.ndarray) -> np.ndarray:
    m = row.max()
    e = np.exp(row - m)
    return e / e.sum()


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


def _make_phon_align_dicts(
    seq: list[str], ms_per_phoneme: int = 60
) -> list[dict]:
    """Build phoneme_alignment list of dicts from a phoneme sequence.

    Default 60 ms/phoneme (> 40 ms short-phoneme threshold).
    """
    result = []
    t = 0
    for p in seq:
        result.append({"phoneme": p, "start_ms": t, "end_ms": t + ms_per_phoneme})
        t += ms_per_phoneme
    return result


@dataclass
class PhonAlign:
    """Minimal object-style phoneme alignment entry."""

    phoneme: str
    start_ms: int
    end_ms: int


# ---------------------------------------------------------------------------
# 1. Basic: span-averaged posterior for a single substitute op
# ---------------------------------------------------------------------------


def test_basic_span_averaged_posterior():
    """Canonical k0 realized as kh — average posterior over 3 frames."""
    canon = ["k0", "uu", "ll"]
    real = ["kh", "uu", "ll"]
    ops = align_phonemes(canon, real)

    # 3 frames total: frame 0 belongs to k0 span (0–60 ms → 0–3 frames)
    # We want 3 identical logit frames covering the k0 span.
    logits = np.vstack([
        _logits({"kh": 2.0, "k0": 1.0}),  # frame 0
        _logits({"kh": 2.0, "k0": 1.0}),  # frame 1
        _logits({"kh": 2.0, "k0": 1.0}),  # frame 2
        _logits({"uu": 5.0}),              # frame 3 (uu span)
        _logits({"ll": 5.0}),              # frame 4 (ll span)
    ])

    # k0: 0–60 ms → frames [0, 3); uu: 60–120 ms → [3, 6); ll: 120–180 ms → [6, 9)
    # But we only have 5 frames, so uu/ll spans hit empty or get clamped — that's fine.
    phon_align = _make_phon_align_dicts(canon, ms_per_phoneme=60)

    gop = compute_forced_boundary_gop(
        logits=logits,
        alignment=ops,
        vocab=VOCAB,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
    )

    # Only the substitute op (k0→kh at align_index 0) should be scored.
    assert len(gop) == 1
    result = gop[0]
    assert isinstance(result, ForcedBoundaryGopAtOp)

    # All 3 frames identical, so mean == per-frame value.
    expected_post = _softmax(np.array([-10.0, -10.0, -10.0, -10.0, -10.0, -10.0, -10.0], dtype=np.float32))
    # Rebuild with the actual logits row.
    row = np.full(len(VOCAB), -10.0, dtype=np.float32)
    row[VOCAB["kh"]] = 2.0
    row[VOCAB["k0"]] = 1.0
    post = _softmax(row)

    assert abs(result.canonical_posterior - float(post[VOCAB["k0"]])) < 1e-5
    assert abs(result.realized_posterior - float(post[VOCAB["kh"]])) < 1e-5
    assert result.n_frames == 3
    assert result.duration_ms == 60
    assert not result.is_short_phoneme
    assert not result.fallback_to_soft_boundary


# ---------------------------------------------------------------------------
# 2. Short phoneme flag (< 40 ms)
# ---------------------------------------------------------------------------


def test_short_phoneme_flag():
    """Phoneme with 30 ms duration is flagged as short."""
    canon = ["k0", "uu", "ll"]
    real = ["kh", "uu", "ll"]
    ops = align_phonemes(canon, real)

    logits = np.vstack([
        _logits({"kh": 2.0, "k0": 1.0}),  # frame 0 (0–20 ms)
        _logits({"uu": 5.0}),              # frame 1
        _logits({"ll": 5.0}),              # frame 2
    ])

    # 30 ms span for k0 → is_short=True
    phon_align = [
        {"phoneme": "k0", "start_ms": 0, "end_ms": 30},
        {"phoneme": "uu", "start_ms": 30, "end_ms": 90},
        {"phoneme": "ll", "start_ms": 90, "end_ms": 150},
    ]

    gop = compute_forced_boundary_gop(
        logits=logits,
        alignment=ops,
        vocab=VOCAB,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
    )

    assert 0 in gop
    result = gop[0]
    assert result.is_short_phoneme
    assert result.duration_ms == 30


# ---------------------------------------------------------------------------
# 3. Short phoneme at exactly threshold is NOT flagged
# ---------------------------------------------------------------------------


def test_exactly_threshold_not_short():
    """Exactly 40 ms is NOT flagged as short (threshold is strict <)."""
    canon = ["k0", "uu", "ll"]
    real = ["kh", "uu", "ll"]
    ops = align_phonemes(canon, real)

    logits = np.vstack([
        _logits({"kh": 2.0, "k0": 1.0}),
        _logits({"kh": 2.0, "k0": 1.0}),
        _logits({"uu": 5.0}),
    ])

    phon_align = [
        {"phoneme": "k0", "start_ms": 0, "end_ms": 40},   # exactly at threshold
        {"phoneme": "uu", "start_ms": 40, "end_ms": 100},
        {"phoneme": "ll", "start_ms": 100, "end_ms": 160},
    ]

    gop = compute_forced_boundary_gop(
        logits=logits,
        alignment=ops,
        vocab=VOCAB,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
    )

    assert 0 in gop
    assert not gop[0].is_short_phoneme


# ---------------------------------------------------------------------------
# 4. Zero-width span → fallback to single-frame soft-boundary
# ---------------------------------------------------------------------------


def test_zero_width_span_fallback_with_emission_frames():
    """start_ms == end_ms → fallback to emission_frames single-frame estimate."""
    canon = ["k0", "uu", "ll"]
    real = ["kh", "uu", "ll"]
    ops = align_phonemes(canon, real)

    logits = np.vstack([
        _logits({"kh": 2.0, "k0": 1.0}),
        _logits({"uu": 5.0}),
        _logits({"ll": 5.0}),
    ])

    phon_align = [
        {"phoneme": "k0", "start_ms": 0, "end_ms": 0},   # zero-width
        {"phoneme": "uu", "start_ms": 0, "end_ms": 60},
        {"phoneme": "ll", "start_ms": 60, "end_ms": 120},
    ]

    # Emission frame 0 is the single-frame fallback.
    gop = compute_forced_boundary_gop(
        logits=logits,
        alignment=ops,
        vocab=VOCAB,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
        emission_frames=[0, 1, 2],
    )

    assert 0 in gop
    result = gop[0]
    assert result.fallback_to_soft_boundary
    assert result.n_frames == 0

    # The fallback estimate matches a single-frame softmax at frame 0.
    row = np.full(len(VOCAB), -10.0, dtype=np.float32)
    row[VOCAB["kh"]] = 2.0
    row[VOCAB["k0"]] = 1.0
    post = _softmax(row)
    assert abs(result.canonical_posterior - float(post[VOCAB["k0"]])) < 1e-5


def test_zero_width_span_no_emission_frames_skipped():
    """Zero-width span with no emission_frames → op skipped entirely."""
    canon = ["k0", "uu", "ll"]
    real = ["kh", "uu", "ll"]
    ops = align_phonemes(canon, real)

    logits = np.vstack([
        _logits({"kh": 2.0, "k0": 1.0}),
        _logits({"uu": 5.0}),
        _logits({"ll": 5.0}),
    ])

    phon_align = [
        {"phoneme": "k0", "start_ms": 0, "end_ms": 0},
        {"phoneme": "uu", "start_ms": 0, "end_ms": 60},
        {"phoneme": "ll", "start_ms": 60, "end_ms": 120},
    ]

    gop = compute_forced_boundary_gop(
        logits=logits,
        alignment=ops,
        vocab=VOCAB,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
        emission_frames=None,
    )

    assert 0 not in gop


# ---------------------------------------------------------------------------
# 5. Phoneme not in vocab → skipped silently
# ---------------------------------------------------------------------------


def test_phoneme_not_in_vocab_skipped():
    """Unknown phoneme (canon or realized) silently skipped."""
    # canon has "xx" which is not in VOCAB
    canon = ["xx", "uu", "ll"]
    real  = ["kh", "uu", "ll"]
    ops   = align_phonemes(canon, real)

    logits = np.vstack([
        _logits({"kh": 2.0}),
        _logits({"uu": 5.0}),
        _logits({"ll": 5.0}),
    ])
    phon_align = _make_phon_align_dicts(canon, ms_per_phoneme=60)

    gop = compute_forced_boundary_gop(
        logits=logits,
        alignment=ops,
        vocab=VOCAB,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
    )

    # "xx" not in VOCAB → op 0 skipped
    assert len(gop) == 0


# ---------------------------------------------------------------------------
# 6. Only substitute ops are scored
# ---------------------------------------------------------------------------


def test_only_substitute_ops_scored():
    """Equal, insert, delete ops produce no GopAtOp entries."""
    canon = ["k0", "uu", "ll", "mm"]
    real  = ["k0", "uu"]          # ll/mm deleted
    ops   = align_phonemes(canon, real)

    logits = _logits({"k0": 5.0}, n_frames=10)
    phon_align = _make_phon_align_dicts(canon, ms_per_phoneme=60)

    gop = compute_forced_boundary_gop(
        logits=logits,
        alignment=ops,
        vocab=VOCAB,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
    )

    # No substitutions → empty map.
    assert gop == {}


# ---------------------------------------------------------------------------
# 7. Multi-frame span: mean matches manual calculation
# ---------------------------------------------------------------------------


def test_multi_frame_mean_matches_manual():
    """Average over K non-identical frames == manual frame-by-frame mean."""
    canon = ["k0", "uu"]
    real  = ["kh", "uu"]
    ops   = align_phonemes(canon, real)

    # 3 frames with different logits for the k0 span (0–60 ms → frames 0–2).
    frame0 = np.full(len(VOCAB), -10.0, dtype=np.float32)
    frame0[VOCAB["kh"]] = 3.0
    frame0[VOCAB["k0"]] = 1.0
    frame1 = np.full(len(VOCAB), -10.0, dtype=np.float32)
    frame1[VOCAB["kh"]] = 2.5
    frame1[VOCAB["k0"]] = 0.5
    frame2 = np.full(len(VOCAB), -10.0, dtype=np.float32)
    frame2[VOCAB["kh"]] = 1.5
    frame2[VOCAB["k0"]] = 1.2
    frame3 = np.full(len(VOCAB), -10.0, dtype=np.float32)
    frame3[VOCAB["uu"]] = 5.0

    logits = np.vstack([frame0, frame1, frame2, frame3])

    phon_align = [
        {"phoneme": "k0", "start_ms": 0, "end_ms": 60},
        {"phoneme": "uu", "start_ms": 60, "end_ms": 120},
    ]

    gop = compute_forced_boundary_gop(
        logits=logits,
        alignment=ops,
        vocab=VOCAB,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
    )

    result = gop[0]
    assert result.n_frames == 3

    # Manual mean
    posts = [_softmax(f) for f in [frame0, frame1, frame2]]
    manual_canon = float(np.mean([p[VOCAB["k0"]] for p in posts]))
    manual_real  = float(np.mean([p[VOCAB["kh"]] for p in posts]))

    assert abs(result.canonical_posterior - manual_canon) < 1e-5
    assert abs(result.realized_posterior  - manual_real)  < 1e-5


# ---------------------------------------------------------------------------
# 8. dict-based phoneme_alignment (manifest format)
# ---------------------------------------------------------------------------


def test_dict_phoneme_alignment():
    """phoneme_alignment as list of dicts (manifest format) works correctly."""
    canon = ["k0", "uu"]
    real  = ["kh", "uu"]
    ops   = align_phonemes(canon, real)

    logits = np.vstack([
        _logits({"kh": 2.0, "k0": 1.0}),
        _logits({"kh": 2.0, "k0": 1.0}),
        _logits({"kh": 2.0, "k0": 1.0}),
        _logits({"uu": 5.0}),
    ])
    phon_align = [
        {"phoneme": "k0", "start_ms": 0, "end_ms": 60},
        {"phoneme": "uu", "start_ms": 60, "end_ms": 120},
    ]

    gop = compute_forced_boundary_gop(
        logits=logits,
        alignment=ops,
        vocab=VOCAB,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
    )
    assert 0 in gop
    assert not gop[0].fallback_to_soft_boundary


# ---------------------------------------------------------------------------
# 9. Object-based phoneme_alignment (Pydantic / dataclass)
# ---------------------------------------------------------------------------


def test_object_phoneme_alignment():
    """phoneme_alignment as list of dataclass objects works correctly."""
    canon = ["k0", "uu"]
    real  = ["kh", "uu"]
    ops   = align_phonemes(canon, real)

    logits = np.vstack([
        _logits({"kh": 2.0, "k0": 1.0}),
        _logits({"kh": 2.0, "k0": 1.0}),
        _logits({"kh": 2.0, "k0": 1.0}),
        _logits({"uu": 5.0}),
    ])
    phon_align = [
        PhonAlign("k0", 0, 60),
        PhonAlign("uu", 60, 120),
    ]

    gop = compute_forced_boundary_gop(
        logits=logits,
        alignment=ops,
        vocab=VOCAB,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
    )
    assert 0 in gop
    assert not gop[0].fallback_to_soft_boundary


# ---------------------------------------------------------------------------
# 10. diagnose_utterance integration — use_forced_boundary_gop=True
# ---------------------------------------------------------------------------


def test_diagnose_utterance_forced_boundary_suppresses_like_soft_boundary():
    """use_forced_boundary_gop=True: high-ratio GOP still suppresses substitution."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real  = ["kh", "uu", "ll", "mm", "ii"]
    # Both k0 and kh nearly tied → ratio ≈ 0.95 → suppressed.
    logits = np.vstack([
        _logits({"kh": 1.05, "k0": 1.0}),
        _logits({"kh": 1.05, "k0": 1.0}),
        _logits({"kh": 1.05, "k0": 1.0}),  # 3 frames for k0 span (0–60 ms)
        _logits({"uu": 5.0}),
        _logits({"uu": 5.0}),
        _logits({"uu": 5.0}),
        _logits({"ll": 5.0}),
        _logits({"ll": 5.0}),
        _logits({"ll": 5.0}),
        _logits({"mm": 5.0}),
        _logits({"mm": 5.0}),
        _logits({"mm": 5.0}),
        _logits({"ii": 5.0}),
        _logits({"ii": 5.0}),
        _logits({"ii": 5.0}),
    ])

    phon_align = _make_phon_align_dicts(canon, ms_per_phoneme=60)

    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=[0.95] * 5,
        logits=logits,
        vocab=VOCAB,
        use_forced_boundary_gop=True,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
    )

    # High ratio (≈ 0.95) should suppress substitution.
    assert diag.errors == []


def test_diagnose_utterance_forced_boundary_keeps_clear_error():
    """use_forced_boundary_gop=True: low-ratio GOP keeps substitution diagnosis."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real  = ["kh", "uu", "ll", "mm", "ii"]
    # kh dominates k0 strongly → ratio ≈ exp(-6) ≈ 0.0025 → kept.
    logits = np.vstack([
        _logits({"kh": 4.0, "k0": -2.0}),
        _logits({"kh": 4.0, "k0": -2.0}),
        _logits({"kh": 4.0, "k0": -2.0}),
        _logits({"uu": 5.0}),
        _logits({"uu": 5.0}),
        _logits({"uu": 5.0}),
        _logits({"ll": 5.0}),
        _logits({"ll": 5.0}),
        _logits({"ll": 5.0}),
        _logits({"mm": 5.0}),
        _logits({"mm": 5.0}),
        _logits({"mm": 5.0}),
        _logits({"ii": 5.0}),
        _logits({"ii": 5.0}),
        _logits({"ii": 5.0}),
    ])

    phon_align = _make_phon_align_dicts(canon, ms_per_phoneme=60)

    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=[0.95] * 5,
        logits=logits,
        vocab=VOCAB,
        use_forced_boundary_gop=True,
        phoneme_alignment=phon_align,
        frame_rate_hz=FRAME_RATE_HZ,
    )

    assert len(diag.errors) == 1
    assert diag.errors[0].canonical_posterior is not None


# ---------------------------------------------------------------------------
# 11. diagnose_utterance default is unchanged (use_forced_boundary_gop=False)
# ---------------------------------------------------------------------------


def test_diagnose_utterance_default_unchanged():
    """Default path (use_forced_boundary_gop=False) behaves as before."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real  = ["kh", "uu", "ll", "mm", "ii"]
    logits = np.vstack([
        _logits({"kh": 4.0, "k0": -2.0}),
        _logits({"uu": 5.0}),
        _logits({"ll": 5.0}),
        _logits({"mm": 5.0}),
        _logits({"ii": 5.0}),
    ])

    # Without emission_frames and without use_forced_boundary_gop, GOP is skipped.
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=[0.95] * 5,
        logits=logits,
        vocab=VOCAB,
        # use_forced_boundary_gop defaults to False
    )
    # Error is still surfaced (GOP gate skipped, confidence gate passes).
    assert len(diag.errors) == 1
    assert diag.errors[0].canonical_posterior is None


def test_diagnose_utterance_forced_boundary_false_with_phoneme_alignment_unchanged():
    """Passing phoneme_alignment but use_forced_boundary_gop=False: no effect."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real  = ["kh", "uu", "ll", "mm", "ii"]
    logits = np.vstack([
        _logits({"kh": 4.0, "k0": -2.0}),
        _logits({"uu": 5.0}),
        _logits({"ll": 5.0}),
        _logits({"mm": 5.0}),
        _logits({"ii": 5.0}),
    ])
    phon_align = _make_phon_align_dicts(canon, ms_per_phoneme=60)

    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=[0.95] * 5,
        logits=logits,
        vocab=VOCAB,
        use_forced_boundary_gop=False,
        phoneme_alignment=phon_align,
    )
    # Without emission_frames and not using forced-boundary, GOP skipped.
    assert len(diag.errors) == 1
    assert diag.errors[0].canonical_posterior is None


# ---------------------------------------------------------------------------
# 12. Regression: compute_substitution_gop unchanged
# ---------------------------------------------------------------------------


def test_compute_substitution_gop_regression():
    """compute_substitution_gop still works after adding forced_boundary_gop."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real  = ["kh", "uu", "ll", "mm", "ii"]
    ops   = align_phonemes(canon, real)
    logits = np.vstack([
        _logits({"kh": 1.0, "k0": 0.5}),
        _logits({"uu": 5.0}),
        _logits({"ll": 5.0}),
        _logits({"mm": 5.0}),
        _logits({"ii": 5.0}),
    ])
    gop = compute_substitution_gop(
        logits=logits,
        emission_frames=[0, 1, 2, 3, 4],
        alignment=ops,
        vocab=VOCAB,
    )
    assert len(gop) == 1
    only = next(iter(gop.values()))
    # Logits 1.0 vs 0.5 → ratio = exp(0.5 - 1.0) ≈ 0.6065.
    assert abs(only.ratio - math.exp(-0.5)) < 1e-3


# ---------------------------------------------------------------------------
# 13. Empty phoneme_alignment → no results (no crash)
# ---------------------------------------------------------------------------


def test_empty_phoneme_alignment():
    """Empty phoneme_alignment list → nothing scored, no exception."""
    canon = ["k0", "uu"]
    real  = ["kh", "uu"]
    ops   = align_phonemes(canon, real)
    logits = _logits({"kh": 2.0, "k0": 1.0}, n_frames=4)

    gop = compute_forced_boundary_gop(
        logits=logits,
        alignment=ops,
        vocab=VOCAB,
        phoneme_alignment=[],
        frame_rate_hz=FRAME_RATE_HZ,
    )
    assert gop == {}


# ---------------------------------------------------------------------------
# 14. use_forced_boundary_gop=True but phoneme_alignment=None → falls back
# ---------------------------------------------------------------------------


def test_forced_boundary_enabled_but_no_alignment_falls_back():
    """use_forced_boundary_gop=True with phoneme_alignment=None → emission_frames path."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real  = ["kh", "uu", "ll", "mm", "ii"]
    logits = np.vstack([
        _logits({"kh": 4.0, "k0": -2.0}),
        _logits({"uu": 5.0}),
        _logits({"ll": 5.0}),
        _logits({"mm": 5.0}),
        _logits({"ii": 5.0}),
    ])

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
        use_forced_boundary_gop=True,
        phoneme_alignment=None,   # ← not provided
    )
    # Falls back to soft-boundary GOP; error is kept (low ratio).
    assert len(diag.errors) == 1
    assert diag.errors[0].canonical_posterior is not None
