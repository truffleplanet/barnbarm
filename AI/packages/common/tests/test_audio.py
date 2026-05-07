"""Unit tests for `bareun_common.audio`.

Covers normalize math (peak/rms hit the requested dBFS target),
silent-input safety (no NaN, no divide-by-zero), shape preservation,
load_wav format guards (mono coercion, sample-rate strict check), and
the load_and_normalize dispatcher.
"""

from __future__ import annotations

import numpy as np
import pytest
import soundfile as sf

from bareun_common.audio import (
    TARGET_SR,
    load_and_normalize,
    load_wav,
    normalize,
    peak_normalize,
    rms_normalize,
)


def _sine(freq: float, duration_s: float, sr: int = TARGET_SR, amp: float = 0.1) -> np.ndarray:
    t = np.arange(int(duration_s * sr), dtype=np.float32) / sr
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def _peak_dbfs(audio: np.ndarray) -> float:
    peak = float(np.max(np.abs(audio)))
    return 20.0 * np.log10(max(peak, 1e-12))


def _rms_dbfs(audio: np.ndarray) -> float:
    rms = float(np.sqrt(np.mean(audio.astype(np.float64) ** 2)))
    return 20.0 * np.log10(max(rms, 1e-12))


# ---------- peak_normalize ----------


def test_peak_normalize_hits_target_dbfs():
    audio = _sine(440, 0.5, amp=0.05)
    out = peak_normalize(audio, target_dbfs=-3.0)
    assert _peak_dbfs(out) == pytest.approx(-3.0, abs=0.01)


def test_peak_normalize_default_target_is_minus_3():
    audio = _sine(440, 0.5, amp=0.5)
    out = peak_normalize(audio)
    assert _peak_dbfs(out) == pytest.approx(-3.0, abs=0.01)


def test_peak_normalize_preserves_shape_and_sign():
    audio = _sine(440, 0.5, amp=0.1)
    out = peak_normalize(audio, target_dbfs=-3.0)
    # Pearson correlation = 1 ⇒ same waveform, only scaled
    assert np.corrcoef(audio, out)[0, 1] == pytest.approx(1.0, abs=1e-6)


def test_peak_normalize_silent_input_returns_zeros_safely():
    audio = np.zeros(1000, dtype=np.float32)
    out = peak_normalize(audio)
    assert np.all(np.isfinite(out))
    assert np.all(out == 0)


def test_peak_normalize_returns_float32():
    audio = np.array([0.1, -0.2, 0.3], dtype=np.float64)
    out = peak_normalize(audio)
    assert out.dtype == np.float32


def test_peak_normalize_does_not_mutate_input():
    audio = _sine(440, 0.5, amp=0.1)
    original = audio.copy()
    _ = peak_normalize(audio)
    np.testing.assert_array_equal(audio, original)


def test_peak_normalize_deterministic():
    audio = _sine(440, 0.5, amp=0.1)
    a = peak_normalize(audio)
    b = peak_normalize(audio)
    np.testing.assert_array_equal(a, b)


# ---------- rms_normalize ----------


def test_rms_normalize_hits_target_dbfs():
    audio = _sine(440, 0.5, amp=0.05)
    out = rms_normalize(audio, target_dbfs=-23.0)
    assert _rms_dbfs(out) == pytest.approx(-23.0, abs=0.01)


def test_rms_normalize_default_target_is_minus_23():
    audio = _sine(440, 0.5, amp=0.5)
    out = rms_normalize(audio)
    assert _rms_dbfs(out) == pytest.approx(-23.0, abs=0.01)


def test_rms_normalize_silent_input_returns_zeros_safely():
    audio = np.zeros(1000, dtype=np.float32)
    out = rms_normalize(audio)
    assert np.all(np.isfinite(out))
    assert np.all(out == 0)


def test_rms_normalize_preserves_shape():
    audio = _sine(440, 0.5, amp=0.1)
    out = rms_normalize(audio)
    assert np.corrcoef(audio, out)[0, 1] == pytest.approx(1.0, abs=1e-6)


# ---------- load_wav ----------


def test_load_wav_reads_mono_float32(tmp_path):
    path = tmp_path / "mono.wav"
    audio = _sine(440, 0.25, amp=0.2)
    sf.write(str(path), audio, TARGET_SR)
    out, sr = load_wav(path)
    assert sr == TARGET_SR
    assert out.dtype == np.float32
    assert out.ndim == 1
    assert len(out) == len(audio)


def test_load_wav_collapses_stereo_to_mono(tmp_path):
    path = tmp_path / "stereo.wav"
    left = _sine(440, 0.25, amp=0.2)
    right = _sine(880, 0.25, amp=0.2)
    sf.write(str(path), np.stack([left, right], axis=1), TARGET_SR)
    out, _ = load_wav(path)
    assert out.ndim == 1
    np.testing.assert_allclose(out, (left + right) / 2.0, atol=1e-3)


def test_load_wav_rejects_wrong_sample_rate(tmp_path):
    path = tmp_path / "wrong_sr.wav"
    sf.write(str(path), _sine(440, 0.25, sr=8000), 8000)
    with pytest.raises(ValueError, match="expected sr=16000"):
        load_wav(path)


# ---------- load_and_normalize ----------


def test_load_and_normalize_none_matches_load_wav(tmp_path):
    path = tmp_path / "x.wav"
    audio = _sine(440, 0.25, amp=0.2)
    sf.write(str(path), audio, TARGET_SR)
    out = load_and_normalize(path, mode="none")
    raw, _ = load_wav(path)
    np.testing.assert_array_equal(out, raw)


def test_load_and_normalize_peak_hits_minus_3(tmp_path):
    path = tmp_path / "x.wav"
    sf.write(str(path), _sine(440, 0.25, amp=0.05), TARGET_SR)
    out = load_and_normalize(path, mode="peak")
    assert _peak_dbfs(out) == pytest.approx(-3.0, abs=0.01)


def test_load_and_normalize_rms_hits_minus_23(tmp_path):
    path = tmp_path / "x.wav"
    sf.write(str(path), _sine(440, 0.25, amp=0.05), TARGET_SR)
    out = load_and_normalize(path, mode="rms")
    assert _rms_dbfs(out) == pytest.approx(-23.0, abs=0.01)


def test_load_and_normalize_unknown_mode_raises(tmp_path):
    path = tmp_path / "x.wav"
    sf.write(str(path), _sine(440, 0.25, amp=0.05), TARGET_SR)
    with pytest.raises(ValueError, match="unknown normalize mode"):
        load_and_normalize(path, mode="loudnorm")  # type: ignore[arg-type]


# ---------- normalize (in-memory variant for lazy loaders) ----------


def test_normalize_none_returns_float32_passthrough():
    audio = np.array([0.1, -0.2, 0.3], dtype=np.float64)
    out = normalize(audio, "none")
    assert out.dtype == np.float32
    np.testing.assert_allclose(out, audio.astype(np.float32))


def test_normalize_peak_matches_peak_normalize():
    audio = _sine(440, 0.25, amp=0.05)
    np.testing.assert_array_equal(normalize(audio, "peak"), peak_normalize(audio))


def test_normalize_rms_matches_rms_normalize():
    audio = _sine(440, 0.25, amp=0.05)
    np.testing.assert_array_equal(normalize(audio, "rms"), rms_normalize(audio))


def test_normalize_unknown_mode_raises():
    audio = np.zeros(10, dtype=np.float32)
    with pytest.raises(ValueError, match="unknown normalize mode"):
        normalize(audio, "loudnorm")  # type: ignore[arg-type]
