"""Audio loading helpers — all downstream modules consume 16 kHz mono float32."""

from __future__ import annotations

from pathlib import Path

import numpy as np

TARGET_SR: int = 16_000


def load_wav(path: str | Path, target_sr: int = TARGET_SR) -> tuple[np.ndarray, int]:
    """Load audio as mono float32 at `target_sr`. Implementation deferred."""
    raise NotImplementedError
