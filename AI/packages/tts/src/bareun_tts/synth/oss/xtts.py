"""Coqui XTTS-v2 backend.

XTTS-v2 is a multilingual zero-shot voice-clone TTS. It accepts raw text
and a short reference wav to clone speaker timbre. This backend declares
support for `raw` and `g2p_pron` — XTTS has an internal tokenizer that
handles Korean, but g2pK pre-processing can still be passed through to
measure effect.

License note: XTTS-v2 uses Coqui Public Model License (CPML) — research
and evaluation only, not for commercial deployment. See:
https://coqui.ai/cpml

Install:
    uv pip install coqui-tts
    # XTTS-v2 weights (~2GB) download on first use, auto.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from bareun_tts.synth import BackendError, InputMode, TTSBackend


@dataclass
class XTTSConfig:
    model_name: str = "tts_models/multilingual/multi-dataset/xtts_v2"
    language: str = "ko"
    device: str = "auto"  # "cuda" | "cpu" | "auto"
    # Path to a short (~6–10s) reference wav of the target speaker.
    # Required — XTTS-v2 is zero-shot clone, no default speaker available.
    speaker_wav: str | None = None


class XTTSBackend(TTSBackend):
    name = "xtts-v2"
    supported_input_modes = frozenset({"raw", "g2p_pron"})

    def __init__(self, config: XTTSConfig | None = None) -> None:
        self.config = config or XTTSConfig()
        self._tts = None
        self._torch = None
        self._sf = None
        self._sample_rate: int = 24000  # XTTS-v2 default

    @property
    def version(self) -> str:
        try:
            import importlib.metadata as md

            return f"xtts-v2:{md.version('coqui-tts')}"
        except Exception:
            try:
                import importlib.metadata as md

                return f"xtts-v2:{md.version('TTS')}"
            except Exception:
                return "xtts-v2:unknown"

    def _resolved_device(self) -> str:
        if self.config.device != "auto":
            return self.config.device
        assert self._torch is not None
        return "cuda" if self._torch.cuda.is_available() else "cpu"

    def _ensure_model(self):
        if self._tts is not None:
            return
        try:
            import torch

            from TTS.api import TTS  # type: ignore[import-untyped]
        except ImportError as e:  # pragma: no cover — runtime only
            raise ImportError(
                "coqui-tts required for XTTS-v2. Install with: uv pip install coqui-tts"
            ) from e
        try:
            import soundfile as sf
        except ImportError as e:  # pragma: no cover
            raise ImportError("soundfile required") from e

        self._torch = torch
        self._sf = sf
        device = self._resolved_device()
        self._tts = TTS(self.config.model_name).to(device)

    def synthesize(
        self,
        text: str,
        *,
        input_mode: InputMode,
        voice_id: str | None = None,
    ) -> bytes:
        self._check_mode(input_mode)
        # Reference audio is required (no built-in Korean speaker for XTTS-v2).
        speaker_wav = voice_id or self.config.speaker_wav
        if not speaker_wav:
            raise BackendError(
                f"{self.name}: speaker_wav required (set config.speaker_wav or pass voice_id)"
            )
        if not Path(speaker_wav).exists():
            raise BackendError(f"{self.name}: speaker_wav not found: {speaker_wav}")

        self._ensure_model()
        assert self._tts is not None and self._sf is not None

        try:
            wav = self._tts.tts(
                text=text,
                speaker_wav=speaker_wav,
                language=self.config.language,
            )
        except Exception as e:
            raise BackendError(f"XTTS synthesis failed: {e}") from e

        buf = io.BytesIO()
        self._sf.write(buf, wav, self._sample_rate, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    def close(self) -> None:
        self._tts = None
        if self._torch is not None and self._torch.cuda.is_available():
            self._torch.cuda.empty_cache()
