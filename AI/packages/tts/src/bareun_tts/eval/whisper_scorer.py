"""faster-whisper wrapper for ASR scoring of TTS output.

Lazy-loads the model so import doesn't trigger a multi-GB download in
environments that don't actually run the pilot.

Short-audio handling: TTS outputs for word/phrase tier are often <1s, which
Whisper transcribes unreliably (it hallucinates common phrases when given
too little acoustic context). We pad each clip with `silence_pad_s` of
zeros on each side before transcription and pass `condition_on_previous_text=False`
to stop the LM from carrying context across independent cases.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path


@dataclass
class WhisperConfig:
    model_size: str = "large-v3"
    device: str = "auto"  # "cpu" | "cuda" | "auto"
    compute_type: str = "default"  # "float16", "int8", etc.
    language: str = "ko"
    beam_size: int = 5
    silence_pad_s: float = 0.5  # prepend/append this much silence to short clips
    # A sentence-like prompt biases Whisper to hallucinate full sentences on
    # short-word audio ("독립" → "다음 영상에서 만나요."). Leave None unless a
    # specific domain hint is known to help.
    initial_prompt: str | None = None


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

    def _pad_wav_bytes(self, wav_path: Path) -> bytes:
        import numpy as np
        import soundfile as sf

        audio, sr = sf.read(str(wav_path), dtype="float32", always_2d=False)
        pad_samples = int(self.config.silence_pad_s * sr)
        if pad_samples <= 0:
            return wav_path.read_bytes()
        silence = np.zeros(pad_samples, dtype=audio.dtype)
        padded = np.concatenate([silence, audio, silence])
        buf = io.BytesIO()
        sf.write(buf, padded, sr, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    def transcribe(self, wav_path: str | Path) -> str:
        """Return raw concatenated transcription text for the wav at `wav_path`.

        Segment-level timestamps are intentionally discarded — CER/PER are
        computed against `expected_pronunciation`, not aligned.
        """
        model = self._ensure_model()
        path = Path(wav_path)
        audio_source: str | io.BytesIO
        if self.config.silence_pad_s > 0:
            audio_source = io.BytesIO(self._pad_wav_bytes(path))
        else:
            audio_source = str(path)
        segments, _info = model.transcribe(
            audio_source,
            language=self.config.language,
            beam_size=self.config.beam_size,
            condition_on_previous_text=False,
            initial_prompt=self.config.initial_prompt,
        )
        return "".join(seg.text for seg in segments).strip()
