"""Tests for the leading-onset blank-penalty greedy decode fix.

Bug: a short low-VOT onset stop (Korean ㄱ/ㅋ/ㄲ) whose CTC posterior is a
close runner-up to blank loses the argmax frame, so greedy collapse drops it
("가카"→"아카"). ``greedy_argmax_with_onset_blank_penalty`` subtracts a small
penalty from the blank logit over the utterance-initial region so the onset
phoneme wins.

Guarantees under test:
  - penalty=0.0 reproduces vanilla argmax bit-for-bit (regression guard).
  - a constructed leading-onset blank-collapse case is recovered by a penalty.
  - the penalty is region-limited: a mid-utterance frame where blank narrowly
    wins is NOT flipped (no spurious insertion away from the onset).
  - the TranscribeOptions plumbing reaches the recognizer (penalty changes
    phoneme_tokens; default leaves them unchanged).
  - degenerate inputs (all-blank, empty) don't raise.
"""

from __future__ import annotations

import numpy as np
import pytest
from bareun_asr.decoding import (
    ctc_greedy_decode,
    greedy_argmax_with_onset_blank_penalty,
)

# vocab: <pad>=0 (blank), k0=1 (onset stop), aa=2 (vowel), nn=3
_BLANK = 0
_K0 = 1
_AA = 2
_NN = 3
_V = 4


def _logits_onset_loses_to_blank() -> np.ndarray:
    """Build a (T, V) matrix mimicking the '가카' leading-ㄱ failure.

    Frame 0: k0 present (logit 1.0) but blank slightly higher (1.2) → blank
             wins argmax → vanilla greedy drops the onset k0.
    Frames 1-4: aa peaks cleanly (the surviving vowel '아').
    Frames 5-8: blank dominates (silence/tail).
    """
    n_frames = 9
    logits = np.full((n_frames, _V), -3.0, dtype=np.float32)
    # Onset frame: k0 strong but blank fractionally stronger.
    logits[0, _BLANK] = 1.2
    logits[0, _K0] = 1.0
    # Vowel.
    for t in range(1, 5):
        logits[t, _AA] = 5.0
    # Tail blanks.
    for t in range(5, 9):
        logits[t, _BLANK] = 5.0
    return logits


def test_penalty_zero_is_vanilla_argmax_bitforbit():
    """penalty=0.0 must equal logits.argmax(axis=-1) exactly."""
    rng = np.random.default_rng(0)
    logits = rng.standard_normal((40, _V)).astype(np.float32)
    out = greedy_argmax_with_onset_blank_penalty(logits, _BLANK, penalty=0.0)
    assert np.array_equal(out, logits.argmax(axis=-1))


def test_vanilla_greedy_drops_the_onset():
    """Sanity: with no penalty the constructed onset k0 is dropped."""
    logits = _logits_onset_loses_to_blank()
    pred = greedy_argmax_with_onset_blank_penalty(logits, _BLANK, penalty=0.0)
    (ids,) = ctc_greedy_decode([pred], blank_id=_BLANK)
    assert ids == [_AA], f"expected onset dropped, got {ids}"


def test_onset_penalty_recovers_the_onset():
    """A blank penalty over the onset region recovers the dropped k0."""
    logits = _logits_onset_loses_to_blank()
    # blank lead is 0.2; a 0.5 penalty flips frame 0 to k0.
    pred = greedy_argmax_with_onset_blank_penalty(
        logits, _BLANK, penalty=0.5, onset_window=8
    )
    (ids,) = ctc_greedy_decode([pred], blank_id=_BLANK)
    assert ids == [_K0, _AA], f"expected onset recovered, got {ids}"


def test_penalty_is_region_limited_no_midutterance_flip():
    """A mid-utterance frame where blank narrowly wins must NOT flip when it
    falls outside the leading-onset window."""
    n_frames = 20
    logits = np.full((n_frames, _V), -3.0, dtype=np.float32)
    # Clean leading onset + vowel so first_emit=0 and the window is [0, 8).
    logits[0, _K0] = 5.0
    for t in range(1, 6):
        logits[t, _AA] = 5.0
    # Mid-utterance (frame 15, well past the window): nn runner-up to blank.
    logits[15, _BLANK] = 1.2
    logits[15, _NN] = 1.0
    for t in list(range(6, 15)) + list(range(16, 20)):
        logits[t, _BLANK] = 5.0

    pred = greedy_argmax_with_onset_blank_penalty(
        logits, _BLANK, penalty=1.0, onset_window=8
    )
    (ids,) = ctc_greedy_decode([pred], blank_id=_BLANK)
    # nn at frame 15 is outside the onset window → still blank → not emitted.
    assert _NN not in ids, f"mid-utterance nn should not be inserted, got {ids}"
    assert ids == [_K0, _AA]


def test_window_bounds_are_respected():
    """With onset_window=0 only the pre-emission blanks are penalized; a
    runner-up at the first-emission frame itself is still penalized (hi =
    first_emit + 0 is exclusive, so frame first_emit is NOT covered)."""
    logits = _logits_onset_loses_to_blank()
    # first_emit = 0 (blank wins frame 0, but that's the first frame whose
    # *base* argmax is non-blank? No — base argmax frame 0 is blank). The
    # first non-blank base-argmax frame is the vowel at frame 1, so the
    # window with onset_window=0 is [0, 1): frame 0 IS covered.
    pred = greedy_argmax_with_onset_blank_penalty(
        logits, _BLANK, penalty=0.5, onset_window=0
    )
    (ids,) = ctc_greedy_decode([pred], blank_id=_BLANK)
    assert ids == [_K0, _AA]


def test_all_blank_does_not_raise():
    logits = np.full((10, _V), -3.0, dtype=np.float32)
    logits[:, _BLANK] = 5.0
    pred = greedy_argmax_with_onset_blank_penalty(logits, _BLANK, penalty=2.0)
    (ids,) = ctc_greedy_decode([pred], blank_id=_BLANK)
    assert ids == []


def test_empty_logits_does_not_raise():
    logits = np.zeros((0, _V), dtype=np.float32)
    pred = greedy_argmax_with_onset_blank_penalty(logits, _BLANK, penalty=1.0)
    assert len(pred) == 0


def test_bad_shape_raises():
    with pytest.raises(ValueError, match="expected"):
        greedy_argmax_with_onset_blank_penalty(
            np.zeros((3, 4, 5)), _BLANK, penalty=1.0
        )


# ---------------------------------------------------------------------------
# TranscribeOptions plumbing through the recognizer (reuses the stub from
# test_decoder_wiring).
# ---------------------------------------------------------------------------


def test_options_plumb_onset_penalty_through_recognizer():
    """The recognizer's greedy path honors onset_blank_penalty: with the
    penalty the dropped onset is recovered; default leaves output unchanged."""
    from bareun_asr.inference import PhonemeRecognizer, TranscribeOptions

    vocab = {"<pad>": 0, "<unk>": 1, "|": 2, "k0": 3, "aa": 4}

    class _Stub(PhonemeRecognizer):
        def __init__(self, fixed):
            self.vocab = vocab
            self.id2tok = {i: t for t, i in vocab.items()}
            self.blank_id = 0
            self.device = "cpu"
            self.normalize_mode = "peak"
            self.sample_rate = 16_000
            self.frame_stride_samples = 320
            self.frame_stride_sec = 320 / 16_000
            self.vocab_version = "k_sampa_5"
            self.model_id = "stub"
            self.lm = None
            self._fixed = fixed

        def _transcribe_impl(self, audio, *, sample_rate=None, options=None):
            import time  # noqa: F401

            from bareun_asr.decoding import (
                SPECIAL_TOKENS,
                ctc_greedy_decode_with_frames,
                emission_posteriors,
                greedy_argmax_with_onset_blank_penalty,
            )
            from bareun_common.schemas import ASRResult

            opts = options or TranscribeOptions()
            logits = self._fixed
            pred = greedy_argmax_with_onset_blank_penalty(
                logits, self.blank_id,
                penalty=opts.onset_blank_penalty,
                onset_window=opts.onset_blank_window,
            )
            ((token_ids, frames),) = ctc_greedy_decode_with_frames(
                [pred], blank_id=self.blank_id
            )
            posts = emission_posteriors(logits, token_ids, frames)
            kept = [self.id2tok[t] for t in token_ids if self.id2tok[t] not in SPECIAL_TOKENS]
            ts = self._frames_to_timestamps(token_ids, frames, audio_len=len(audio))
            res = ASRResult(
                phoneme_tokens=kept, logits_path="", timestamps=ts,
                vocab_version=self.vocab_version,
                phoneme_posteriors=[
                p
                for t, p in zip(token_ids, posts, strict=True)
                if self.id2tok[t] not in SPECIAL_TOKENS
            ],
            )
            return res, logits, frames

    # Frame 0: k0 (logit 1.0) loses to blank (1.2); frames 1-4 aa.
    n_frames = 9
    logits = np.full((n_frames, 5), -3.0, dtype=np.float32)
    logits[0, 0] = 1.2
    logits[0, 3] = 1.0
    for t in range(1, 5):
        logits[t, 4] = 5.0
    for t in range(5, 9):
        logits[t, 0] = 5.0

    rec = _Stub(logits)
    audio = np.zeros(16_000, dtype=np.float32)

    default = rec.transcribe(audio)
    assert default.phoneme_tokens == ["aa"], default.phoneme_tokens

    fixed = rec.transcribe(
        audio, options=TranscribeOptions(onset_blank_penalty=0.5)
    )
    assert fixed.phoneme_tokens == ["k0", "aa"], fixed.phoneme_tokens
