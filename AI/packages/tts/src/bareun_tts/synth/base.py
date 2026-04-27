"""TTS backend abstract base class.

All concrete adapters (Google, Clova, OpenAI, Typecast, MMS, XTTS, VITS)
subclass `TTSBackend` and implement `synthesize`. The experiment runner
treats backends polymorphically and pairs them with an `InputMode` to
produce one wav per test case.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Literal

InputMode = Literal["raw", "g2p_pron", "jamo"]
INPUT_MODES: tuple[InputMode, ...] = ("raw", "g2p_pron", "jamo")


class BackendError(RuntimeError):
    """Raised when a backend cannot synthesize (network, quota, unsupported mode)."""


class TTSBackend(ABC):
    """Abstract TTS backend.

    Subclasses declare which input modes they accept via `supported_input_modes`.
    Raw text is what the user types (문어). `g2p_pron` is g2pK's 한글 surface
    output. `jamo` is the separated-jamo string from `G2PResult.phoneme_seq`.
    """

    name: str
    version: str
    supported_input_modes: frozenset[InputMode]

    @abstractmethod
    def synthesize(
        self,
        text: str,
        *,
        input_mode: InputMode,
        voice_id: str | None = None,
    ) -> bytes:
        """Return WAV-encoded audio bytes for `text` under `input_mode`.

        Raises:
            BackendError: on network/quota/encoding failures.
            ValueError: on `input_mode` not in `supported_input_modes`.
        """

    def close(self) -> None:
        """Release sessions/models. Default no-op; override for GPU-backed adapters."""
        return None

    def _check_mode(self, input_mode: InputMode) -> None:
        if input_mode not in self.supported_input_modes:
            raise ValueError(
                f"{self.name}: input_mode={input_mode!r} not supported "
                f"(accepts {sorted(self.supported_input_modes)})"
            )
