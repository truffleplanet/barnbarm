"""faster-whisper wrapper for ASR scoring of TTS output.

Lazy-loads the model so import doesn't trigger a multi-GB download in
environments that don't actually run the pilot.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class WhisperConfig:
    model_size: str = "large-v3"
    device: str = "auto"  # "cpu" | "cuda" | "auto"
    compute_type: str = "default"  # "float16", "int8", etc.
    language: str = "ko"
    beam_size: int = 5


class WhisperScorer:
    """Transcribe TTS output wavs for CER/PER computation.

    One instance per run. Reuses the loaded model across all cases to
    avoid per-case model startup cost.
    """

    def __init__(self, config: WhisperConfig | None = None) -> None:
        self.config = config or WhisperConfig()
        self._model = None

    def _ensure_model(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as e:  # pragma: no cover — runtime only
                raise ImportError(
                    "faster-whisper is required for Whisper scoring. "
                    "Install with: uv sync --extra eval"
                ) from e
            self._model = WhisperModel(
                self.config.model_size,
                device=self.config.device,
                compute_type=self.config.compute_type,
            )
        return self._model

    @property
    def version(self) -> str:
        return f"faster-whisper:{self.config.model_size}"

    def transcribe(self, wav_path: str | Path) -> str:
        """Return raw concatenated transcription text for the wav at `wav_path`.

        Segment-level timestamps are intentionally discarded — CER/PER are
        computed against `expected_pronunciation`, not aligned. If you need
        per-phoneme timing later, switch to the pipeline's ASR module.
        """
        model = self._ensure_model()
        segments, _info = model.transcribe(
            str(wav_path),
            language=self.config.language,
            beam_size=self.config.beam_size,
        )
        return "".join(seg.text for seg in segments).strip()
