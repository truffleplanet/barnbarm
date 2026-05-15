"""Supertonic v2 backend for the experiment harness.

This adapter is a thin wrapper around `bareun_tts.engines.supertonic` so the
evaluation runner and production callers share one codepath. Voice-tuning
knobs (voice id, speed, total_steps) live in `SupertonicConfig` and are
mirrored into a `SupertonicOptions` per call.

Supertonic has its own internal text frontend (Korean handled when
`lang="ko"`), so `g2p_pron` mode is supported only as a passthrough — the
experiment harness uses it to measure whether external g2pK preprocessing
helps or hurts.
"""

from __future__ import annotations

from dataclasses import dataclass

from bareun_common.logging_util import get_logger
from bareun_tts.engines.supertonic import SupertonicEngine, SupertonicOptions
from bareun_tts.synth import BackendError, InputMode, TTSBackend

logger = get_logger(__name__)


@dataclass
class SupertonicConfig:
    voice: str = "F2"
    language: str = "ko"
    speed: float = 1.05
    total_steps: int = 5
    silence_duration: float = 0.3
    # Optional override path for cached ONNX weights (None = supertonic default).
    model_dir: str | None = None
    auto_download: bool = True


class SupertonicBackend(TTSBackend):
    name = "supertonic-v2"
    supported_input_modes = frozenset({"raw", "g2p_pron"})

    def __init__(self, config: SupertonicConfig | None = None) -> None:
        self.config = config or SupertonicConfig()
        self._engine = SupertonicEngine(
            model_dir=self.config.model_dir,
            auto_download=self.config.auto_download,
        )

    @property
    def version(self) -> str:
        try:
            import importlib.metadata as md

            return f"supertonic-v2:supertonic:{md.version('supertonic')}"
        except Exception as e:
            logger.debug(
                "supertonic version lookup failed",
                extra={
                    "backend": self.name,
                    "package": "supertonic",
                    "error_type": type(e).__name__,
                },
            )
            return "supertonic-v2:supertonic:unknown"

    def _options(self, voice_id: str | None) -> SupertonicOptions:
        return SupertonicOptions(
            voice=voice_id or self.config.voice,
            language=self.config.language,
            speed=self.config.speed,
            total_steps=self.config.total_steps,
            silence_duration=self.config.silence_duration,
        )

    def synthesize(
        self,
        text: str,
        *,
        input_mode: InputMode,
        voice_id: str | None = None,
    ) -> bytes:
        self._check_mode(input_mode)
        try:
            return self._engine.synthesize_wav_bytes(text, self._options(voice_id))
        except ValueError as e:
            # Engine raises ValueError for unknown voice / unsupported lang.
            logger.warning(
                "Supertonic synthesis rejected — invalid voice/lang",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "voice": voice_id or self.config.voice,
                    "language": self.config.language,
                    "error_type": type(e).__name__,
                },
            )
            raise BackendError(f"{self.name}: {e}") from e
        except Exception as e:
            logger.warning(
                "Supertonic synthesis failed",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "voice": voice_id or self.config.voice,
                    "language": self.config.language,
                    "text_length": len(text),
                    "error_type": type(e).__name__,
                },
            )
            raise BackendError(f"Supertonic synthesis failed: {e}") from e

    def close(self) -> None:
        self._engine.close()
