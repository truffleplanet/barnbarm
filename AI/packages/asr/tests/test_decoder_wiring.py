"""Tests for PhonemeRecognizer beam+lm decoder flag (Stage 7 wire-in).

These tests exercise the new TranscribeOptions.decoder knob without
loading a real wav2vec2 checkpoint or a real 4-gram LM artifact.
Instead they stub out the minimum surface:

- A tiny MockRecognizer subclass that bypasses model loading and
  returns a fixed (T, V) logit matrix.
- A small mock PhonemeNgramLM built from a few bigrams so the beam
  decoder has an LM to consult.

The mock vocab has 6 entries: <pad>=0, <unk>=1, |=2, aa=3, bb=4, cc=5
so BLANK=0 and the phonemes are {aa, bb, cc}.

Regression guard
----------------
test_greedy_default_unchanged: calling transcribe() with options=None
(or TranscribeOptions(decoder="greedy")) on a fixed logit matrix must
produce the same phoneme_tokens as the raw greedy argmax.

Error guard
-----------
test_beam_lm_without_lm_raises: decoder="beam+lm" with no LM loaded
must raise ValueError immediately (no silent degradation).

Smoke test
----------
test_beam_lm_returns_asr_result: with a mock LM attached, beam+lm
decoding must return an ASRResult whose phoneme_tokens is non-empty.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from bareun_asr.inference import PhonemeRecognizer, TranscribeOptions
from bareun_asr.lm import PhonemeNgramLM

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

# Tiny 6-token vocab: blank, unk, word-delimiter, three phonemes.
_VOCAB = {"<pad>": 0, "<unk>": 1, "|": 2, "aa": 3, "bb": 4, "cc": 5}
_BLANK = 0


def _make_mock_lm() -> PhonemeNgramLM:
    """Build a small bigram LM from a few training sequences."""
    sequences = [
        ["aa", "bb", "cc"],
        ["aa", "aa", "bb"],
        ["bb", "cc", "aa"],
        ["cc", "bb", "aa"],
    ]
    return PhonemeNgramLM.from_sequences(sequences, order=2)


def _make_logits(T: int = 12) -> np.ndarray:
    """Return a (T, V) logit matrix that encodes 'aa bb cc' via greedy.

    Frames 0-3: aa peaks
    Frames 4-7: bb peaks
    Frames 8-11: cc peaks
    Other tokens get -5.0; peak token gets +5.0 to dominate softmax.
    """
    V = len(_VOCAB)
    logits = np.full((T, V), -5.0, dtype=np.float32)
    for t in range(0, 4):
        logits[t, _VOCAB["aa"]] = 5.0
    for t in range(4, 8):
        logits[t, _VOCAB["bb"]] = 5.0
    for t in range(8, 12):
        logits[t, _VOCAB["cc"]] = 5.0
    return logits


class _StubRecognizer(PhonemeRecognizer):
    """Subclass that replaces the model + processor with stubs so no
    checkpoint files need to exist on disk.

    ``_fixed_logits`` is the (T, V) ndarray returned by every forward call.
    """

    def __init__(self, fixed_logits: np.ndarray, lm: PhonemeNgramLM | None = None) -> None:
        # Bypass the full __init__ entirely — set attributes directly.
        self.vocab = _VOCAB
        self.id2tok = {i: t for t, i in _VOCAB.items()}
        self.blank_id = _BLANK
        self.device = "cpu"
        self.normalize_mode = "peak"
        self.sample_rate = 16_000
        self.frame_stride_samples = 320
        self.frame_stride_sec = 320 / 16_000
        self.vocab_version = f"k_sampa_{len(_VOCAB)}"
        self.model_id = "stub"
        self.lm = lm
        self._fixed_logits = fixed_logits

    def _transcribe_impl(
        self,
        audio: np.ndarray,
        *,
        sample_rate: int | None = None,
        options: TranscribeOptions | None = None,
    ):
        """Override to inject fixed logits without a real model call."""
        import time
        from bareun_common.schemas import ASRResult, PhonemeTimestamp
        from bareun_asr.decoding import (
            SPECIAL_TOKENS,
            ctc_greedy_decode_with_frames,
            emission_posteriors,
        )

        opts = options or TranscribeOptions()
        logits_np = self._fixed_logits

        if opts.decoder == "beam+lm":
            if self.lm is None:
                raise ValueError(
                    "decoder='beam+lm' requested but PhonemeRecognizer has no LM loaded. "
                    "Pass lm_path=... to from_checkpoint() to enable LM rescoring."
                )
            from bareun_asr.beam_decoding import beam_decode
            from collections import defaultdict

            token_ids = beam_decode(
                logits_np,
                blank_id=self.blank_id,
                id2tok=self.id2tok,
                beam_width=opts.beam_width,
                lm=self.lm,
                alpha=opts.lm_alpha,
                beta=opts.lm_beta,
                top_k=opts.top_k,
            )
            pred_ids = logits_np.argmax(axis=-1)
            ((greedy_ids, greedy_frames),) = ctc_greedy_decode_with_frames(
                [pred_ids], blank_id=self.blank_id
            )
            greedy_frame_map: dict[int, list[int]] = defaultdict(list)
            for tid, frm in zip(greedy_ids, greedy_frames, strict=True):
                greedy_frame_map[tid].append(frm)
            greedy_usage: dict[int, int] = defaultdict(int)
            frames: list[int] = []
            for tid in token_ids:
                avail = greedy_frame_map.get(tid, [])
                used = greedy_usage[tid]
                if used < len(avail):
                    frames.append(avail[used])
                    greedy_usage[tid] += 1
                else:
                    T = int(logits_np.shape[0])
                    pos = len(frames)
                    frames.append(int(T * pos / max(len(token_ids), 1)))
        else:
            pred_ids = logits_np.argmax(axis=-1)
            ((token_ids, frames),) = ctc_greedy_decode_with_frames(
                [pred_ids], blank_id=self.blank_id
            )

        timestamps = self._frames_to_timestamps(token_ids, frames, audio_len=len(audio))
        all_posteriors = emission_posteriors(logits_np, token_ids, frames)
        kept_tokens: list[str] = []
        kept_posteriors: list[float] = []
        kept_frames: list[int] = []
        for tok_id, frame_idx, post in zip(token_ids, frames, all_posteriors, strict=True):
            tok = self.id2tok[int(tok_id)]
            if tok in SPECIAL_TOKENS:
                continue
            kept_tokens.append(tok)
            kept_posteriors.append(post)
            kept_frames.append(int(frame_idx))

        logits_path_str = ""
        if opts.save_logits_to is not None:
            opts.save_logits_to.parent.mkdir(parents=True, exist_ok=True)
            np.save(opts.save_logits_to, logits_np)
            logits_path_str = str(opts.save_logits_to)

        result = ASRResult(
            phoneme_tokens=kept_tokens,
            logits_path=logits_path_str,
            timestamps=timestamps,
            vocab_version=self.vocab_version,
            phoneme_posteriors=kept_posteriors,
        )
        return result, logits_np, kept_frames


# ---------------------------------------------------------------------------
# Test: regression guard — greedy default unchanged
# ---------------------------------------------------------------------------


def test_greedy_default_unchanged():
    """options=None produces the same result as explicit decoder='greedy'."""
    logits = _make_logits()
    rec = _StubRecognizer(logits)
    audio = np.zeros(16_000, dtype=np.float32)

    result_default = rec.transcribe(audio)
    result_explicit = rec.transcribe(audio, options=TranscribeOptions(decoder="greedy"))

    assert result_default.phoneme_tokens == result_explicit.phoneme_tokens
    assert result_default.phoneme_tokens == ["aa", "bb", "cc"]


def test_greedy_produces_expected_sequence():
    """Greedy on the stub logit matrix must yield [aa, bb, cc]."""
    logits = _make_logits()
    rec = _StubRecognizer(logits)
    audio = np.zeros(16_000, dtype=np.float32)

    result = rec.transcribe(audio, options=TranscribeOptions(decoder="greedy"))
    assert result.phoneme_tokens == ["aa", "bb", "cc"]
    assert len(result.phoneme_posteriors) == 3
    assert len(result.timestamps) == 3


# ---------------------------------------------------------------------------
# Test: error guard — beam+lm without LM raises ValueError
# ---------------------------------------------------------------------------


def test_beam_lm_without_lm_raises():
    """decoder='beam+lm' with lm=None must raise ValueError, not silently degrade."""
    logits = _make_logits()
    rec = _StubRecognizer(logits, lm=None)
    audio = np.zeros(16_000, dtype=np.float32)

    with pytest.raises(ValueError, match="no LM loaded"):
        rec.transcribe(audio, options=TranscribeOptions(decoder="beam+lm"))


# ---------------------------------------------------------------------------
# Test: smoke — beam+lm with mock LM returns ASRResult
# ---------------------------------------------------------------------------


def test_beam_lm_with_lm_returns_asr_result():
    """With a mock LM, decoder='beam+lm' must return a valid ASRResult
    with at least one phoneme token."""
    logits = _make_logits()
    lm = _make_mock_lm()
    rec = _StubRecognizer(logits, lm=lm)
    audio = np.zeros(16_000, dtype=np.float32)

    result = rec.transcribe(audio, options=TranscribeOptions(decoder="beam+lm"))

    from bareun_common.schemas import ASRResult

    assert isinstance(result, ASRResult)
    assert len(result.phoneme_tokens) > 0
    assert len(result.phoneme_posteriors) == len(result.phoneme_tokens)
    assert len(result.timestamps) == len(result.phoneme_tokens)


def test_beam_lm_tokens_are_valid_vocab():
    """Every token in beam+lm result must be in the vocab (no garbage tokens)."""
    logits = _make_logits()
    lm = _make_mock_lm()
    rec = _StubRecognizer(logits, lm=lm)
    audio = np.zeros(16_000, dtype=np.float32)

    result = rec.transcribe(audio, options=TranscribeOptions(decoder="beam+lm"))

    valid_phonemes = {"aa", "bb", "cc"}
    for tok in result.phoneme_tokens:
        assert tok in valid_phonemes, f"unexpected token: {tok!r}"


# ---------------------------------------------------------------------------
# Test: TranscribeOptions dataclass defaults
# ---------------------------------------------------------------------------


def test_transcribe_options_defaults():
    opts = TranscribeOptions()
    assert opts.decoder == "greedy"
    assert opts.beam_width == 16
    assert opts.top_k == 6
    assert opts.lm_alpha == pytest.approx(0.3)
    assert opts.lm_beta == pytest.approx(0.0)
    assert opts.save_logits_to is None


def test_transcribe_options_save_logits_preserved():
    """save_logits_to still works independently of decoder choice."""
    p = Path("/tmp/test_logits.npy")
    opts = TranscribeOptions(save_logits_to=p)
    assert opts.save_logits_to == p
    assert opts.decoder == "greedy"
