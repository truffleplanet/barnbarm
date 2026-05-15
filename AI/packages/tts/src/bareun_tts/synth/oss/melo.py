"""MeloTTS backend (MyShell AI, MIT license).

MeloTTS ships a Korean-specific checkpoint that applies its own internal
Korean G2P (based on g2pk) during synthesis — so `raw` input is the
intended usage. `g2p_pron` is also accepted so the pilot can measure
whether an external g2p preprocessing pass changes behavior.

Install (non-trivial, requires git):

    uv pip install "melo @ git+https://github.com/myshell-ai/MeloTTS.git"

Also requires unidic (for Japanese pipeline that is imported at startup
but unused for Korean):

    uv run python -m unidic download
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from bareun_common.logging_util import get_logger
from bareun_tts.synth import BackendError, InputMode, TTSBackend

logger = get_logger(__name__)


@dataclass
class MeloConfig:
    language: str = "KR"
    device: str = "auto"  # "cuda" | "cpu" | "auto"
    speed: float = 1.0


class MeloTTSBackend(TTSBackend):
    name = "melo-tts-kr"
    supported_input_modes = frozenset({"raw", "g2p_pron"})

    def __init__(self, config: MeloConfig | None = None) -> None:
        self.config = config or MeloConfig()
        self._model = None
        self._speaker_id: int | None = None
        self._torch = None
        self._sf = None
        self._sample_rate: int = 44100

    @property
    def version(self) -> str:
        try:
            import importlib.metadata as md

            return f"melo-tts-kr:{md.version('melo')}"
        except Exception as e:
            logger.debug(
                "melo version lookup failed",
                extra={
                    "backend": self.name,
                    "package": "melo",
                    "error_type": type(e).__name__,
                },
            )
            return "melo-tts-kr:unknown"

    def _resolved_device(self) -> str:
        if self.config.device != "auto":
            return self.config.device
        assert self._torch is not None
        return "cuda" if self._torch.cuda.is_available() else "cpu"

    def _ensure_model(self):
        if self._model is not None:
            return
        try:
            import torch

            from melo.api import TTS
        except ImportError as e:  # pragma: no cover — runtime only
            logger.error(
                "MeloTTS init failed — missing dependency",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "missing_package": "melo",
                    "language": self.config.language,
                    "error_type": type(e).__name__,
                },
            )
            raise ImportError(
                "melo is required for MeloTTS. Install with: "
                'uv pip install "melo @ git+https://github.com/myshell-ai/MeloTTS.git" '
                "&& uv run python -m unidic download"
            ) from e
        try:
            import soundfile as sf
        except ImportError as e:  # pragma: no cover
            logger.error(
                "MeloTTS init failed — missing dependency",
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
        self._model = TTS(language=self.config.language, device=device)
        spk2id = self._model.hps.data.spk2id
        self._speaker_id = spk2id[self.config.language]
        self._sample_rate = int(self._model.hps.data.sampling_rate)
        logger.info(
            "MeloTTS model loaded",
            extra={
                "backend": self.name,
                "language": self.config.language,
                "device": device,
                "sample_rate": self._sample_rate,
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
        if voice_id:
            raise ValueError(f"{self.name}: voice_id not supported; pass None")
        self._ensure_model()
        assert self._model is not None and self._sf is not None and self._speaker_id is not None

        try:
            audio = self._model.tts_to_file(
                text,
                self._speaker_id,
                output_path=None,  # returns numpy when None (monkey-patched in some versions)
                speed=self.config.speed,
                quiet=True,
            )
        except TypeError as e:
            # Older MeloTTS versions require an output_path. Use an in-memory
            # temp-file-free codepath: synthesize → read back bytes.
            logger.debug(
                "MeloTTS tts_to_file rejected output_path=None — using legacy tts() path",
                extra={
                    "backend": self.name,
                    "fallback": "legacy_tts",
                    "error_type": type(e).__name__,
                },
            )
            audio = self._model.tts(text, self._speaker_id, speed=self.config.speed)
        except Exception as e:
            logger.warning(
                "MeloTTS synthesis failed",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "language": self.config.language,
                    "text_length": len(text),
                    "error_type": type(e).__name__,
                },
            )
            raise BackendError(f"MeloTTS synthesis failed: {e}") from e

        if audio is None:
            raise BackendError("MeloTTS returned no waveform")

        buf = io.BytesIO()
        self._sf.write(buf, audio, self._sample_rate, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    def close(self) -> None:
        self._model = None
        if self._torch is not None and self._torch.cuda.is_available():
            self._torch.cuda.empty_cache()
