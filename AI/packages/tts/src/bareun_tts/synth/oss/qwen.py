"""Qwen3-TTS-12Hz-0.6B-Base open-weight backend (Apache-2.0).

Qwen3-TTS-12Hz-0.6B-Base is the open-weight variant of the Qwen3-TTS family
(the DashScope-hosted `qwen3-tts-flash` is a separate closed model). It is a
zero-shot voice-clone TTS that covers 10 languages including Korean, so it
requires a short reference wav (speaker timbre + ref_text) just like
XTTS-v2.

License: Apache-2.0 (commercial use allowed).

Install (heavy — pulls Qwen3-TTS weights ~1.2GB on first run):
    uv pip install "qwen-tts" soundfile
    # optional, for throughput on CUDA 12+:
    uv pip install --no-build-isolation flash-attn
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from bareun_common.logging_util import get_logger
from bareun_tts.synth import BackendError, InputMode, TTSBackend

logger = get_logger(__name__)


@dataclass
class QwenOSSConfig:
    model_name: str = "Qwen/Qwen3-TTS-12Hz-0.6B-Base"
    language: str = "Korean"
    device: str = "auto"  # "cuda" | "cpu" | "auto"
    dtype: str = "bfloat16"  # "bfloat16" | "float16" | "float32"
    attn_implementation: str = "sdpa"  # "sdpa" | "flash_attention_2" | "eager"
    # Short (~6–10s) reference wav; required for voice clone.
    ref_audio: str | None = None
    # Transcript of the ref_audio — Qwen3-TTS uses this to disentangle content
    # from timbre. Should match the reference wav closely.
    ref_text: str | None = None


class QwenOSSBackend(TTSBackend):
    name = "qwen3-tts-0.6b"
    supported_input_modes = frozenset({"raw", "g2p_pron"})

    def __init__(self, config: QwenOSSConfig | None = None) -> None:
        self.config = config or QwenOSSConfig()
        self._model = None
        self._torch = None
        self._sf = None
        self._sample_rate: int = 24000  # overwritten from model.generate_voice_clone

    @property
    def version(self) -> str:
        try:
            import importlib.metadata as md

            return f"qwen3-tts-0.6b:qwen-tts:{md.version('qwen-tts')}"
        except Exception as e:
            logger.debug(
                "qwen version lookup failed",
                extra={
                    "backend": self.name,
                    "package": "qwen-tts",
                    "error_type": type(e).__name__,
                },
            )
            return "qwen3-tts-0.6b:qwen-tts:unknown"

    def _resolved_device(self) -> str:
        if self.config.device != "auto":
            return self.config.device
        assert self._torch is not None
        return "cuda" if self._torch.cuda.is_available() else "cpu"

    def _resolved_dtype(self):
        assert self._torch is not None
        t = self._torch
        return {"bfloat16": t.bfloat16, "float16": t.float16, "float32": t.float32}[self.config.dtype]

    def _ensure_model(self):
        if self._model is not None:
            return
        try:
            import torch

            from qwen_tts import Qwen3TTSModel  # type: ignore[import-not-found]
        except ImportError as e:  # pragma: no cover — runtime only
            logger.error(
                "Qwen3-TTS init failed — missing dependency",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "missing_package": "qwen-tts",
                    "model_name": self.config.model_name,
                    "error_type": type(e).__name__,
                },
            )
            raise ImportError(
                "qwen-tts is required for Qwen3-TTS OSS. Install with: uv pip install qwen-tts"
            ) from e
        try:
            import soundfile as sf
        except ImportError as e:  # pragma: no cover
            logger.error(
                "Qwen3-TTS init failed — missing dependency",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "missing_package": "soundfile",
                    "error_type": type(e).__name__,
                },
            )
            raise ImportError("soundfile required") from e

        self._torch = torch
        self._sf = sf
        device = self._resolved_device()
        device_map = f"{device}:0" if device == "cuda" else device
        self._model = Qwen3TTSModel.from_pretrained(
            self.config.model_name,
            device_map=device_map,
            dtype=self._resolved_dtype(),
            attn_implementation=self.config.attn_implementation,
        )
        logger.info(
            "Qwen3-TTS model loaded",
            extra={
                "backend": self.name,
                "model_name": self.config.model_name,
                "device": device,
                "dtype": self.config.dtype,
                "attn_implementation": self.config.attn_implementation,
            },
        )

    def synthesize(
        self,
        text: str,
        *,
        input_mode: InputMode,
        voice_id: str | None = None,
    ) -> bytes:
        self._check_mode(input_mode)
        ref_audio = voice_id or self.config.ref_audio
        if not ref_audio:
            raise BackendError(
                f"{self.name}: ref_audio required (set config.ref_audio or pass voice_id)"
            )
        if not self.config.ref_text:
            raise BackendError(f"{self.name}: config.ref_text required (transcript of ref_audio)")
        # Local file or URL both supported by qwen-tts; local paths must exist.
        if not ref_audio.startswith(("http://", "https://")) and not Path(ref_audio).exists():
            raise BackendError(f"{self.name}: ref_audio not found: {ref_audio}")

        self._ensure_model()
        assert self._model is not None and self._sf is not None

        try:
            wavs, sr = self._model.generate_voice_clone(
                text=text,
                language=self.config.language,
                ref_audio=ref_audio,
                ref_text=self.config.ref_text,
            )
        except Exception as e:
            logger.warning(
                "Qwen3-TTS synthesis failed",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "language": self.config.language,
                    "text_length": len(text),
                    "error_type": type(e).__name__,
                },
            )
            raise BackendError(f"Qwen3-TTS synthesis failed: {e}") from e

        if wavs is None or len(wavs) == 0:
            raise BackendError("Qwen3-TTS returned no waveform")

        self._sample_rate = int(sr)
        buf = io.BytesIO()
        self._sf.write(buf, wavs[0], self._sample_rate, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    def close(self) -> None:
        self._model = None
        if self._torch is not None and self._torch.cuda.is_available():
            self._torch.cuda.empty_cache()
