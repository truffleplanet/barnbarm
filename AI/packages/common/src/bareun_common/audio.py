"""Audio loading + normalization helpers.

All downstream modules consume 16 kHz mono float32. Normalization is
applied identically on train and eval — see asr-stage1.5-preprocessing.md
for the source-mismatch evidence that drives this.

Functions are stateless and deterministic: the same input wav always
normalizes to the same output, so train/eval/diagnosis paths stay in sync.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import numpy as np
import soundfile as sf

TARGET_SR: int = 16_000

NormalizeMode = Literal["peak", "rms", "none"]

_SILENCE_AMP_EPS = 1e-9


def _dbfs_to_amp(dbfs: float) -> float:
    return float(10.0 ** (dbfs / 20.0))


def _peak_amp(audio: np.ndarray) -> float:
    if audio.size == 0:
        return 0.0
    return float(np.max(np.abs(audio)))


def _rms_amp(audio: np.ndarray) -> float:
    if audio.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(audio.astype(np.float64) ** 2)))


def peak_normalize(audio: np.ndarray, target_dbfs: float = -3.0) -> np.ndarray:
    """Scale `audio` so its peak amplitude equals `target_dbfs`.

    Silent audio (peak below numerical floor) passes through unchanged
    rather than dividing by zero. Returns float32; input is not mutated.
    """
    peak = _peak_amp(audio)
    out = audio.astype(np.float32, copy=True)
    if peak <= _SILENCE_AMP_EPS:
        return out
    return out * np.float32(_dbfs_to_amp(target_dbfs) / peak)


def rms_normalize(audio: np.ndarray, target_dbfs: float = -23.0) -> np.ndarray:
    """Scale `audio` so its RMS amplitude equals `target_dbfs`.

    Silent audio passes through unchanged. Returns float32; input is not
    mutated.
    """
    rms = _rms_amp(audio)
    out = audio.astype(np.float32, copy=True)
    if rms <= _SILENCE_AMP_EPS:
        return out
    return out * np.float32(_dbfs_to_amp(target_dbfs) / rms)


def load_wav(path: str | Path, target_sr: int = TARGET_SR) -> tuple[np.ndarray, int]:
    """Load `path` as mono float32. Raises if the file's sample rate differs.

    The dataset is already 16 kHz everywhere; mismatches indicate a path
    or corpus error and should fail loudly rather than be silently
    resampled.
    """
    audio, sr = sf.read(str(path), dtype="float32")
    if sr != target_sr:
        raise ValueError(f"{path}: expected sr={target_sr}, got {sr}")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    return audio.astype(np.float32, copy=False), sr


def normalize(audio: np.ndarray, mode: NormalizeMode) -> np.ndarray:
    """Apply `mode` to an already-loaded waveform.

    Mirrors `load_and_normalize` for the case where audio was decoded
    elsewhere (e.g. in a lazy `Dataset.__getitem__` or by `datasets.Audio`)
    and only the normalization step is needed.
    """
    if mode == "none":
        return audio.astype(np.float32, copy=False)
    if mode == "peak":
        return peak_normalize(audio)
    if mode == "rms":
        return rms_normalize(audio)
    raise ValueError(f"unknown normalize mode: {mode!r}")


def load_and_normalize(
    path: str | Path,
    mode: NormalizeMode,
    sample_rate: int = TARGET_SR,
) -> np.ndarray:
    """Load + normalize in one call. `mode='none'` returns raw mono float32."""
    audio, _ = load_wav(path, target_sr=sample_rate)
    return normalize(audio, mode)
