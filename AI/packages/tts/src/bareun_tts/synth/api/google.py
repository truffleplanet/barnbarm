"""Google Cloud Text-to-Speech backend.

Google accepts raw Korean text (SSML allowed). It does not expose a
pure-jamo input path, so this backend declares support only for `raw` and
`g2p_pron` — the latter is the developer's choice to feed pre-g2pK 발음형
text as if it were orthographic.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from bareun_common.logging_util import get_logger
from bareun_tts.settings import TTSSecrets
from bareun_tts.synth import BackendError, InputMode, TTSBackend

logger = get_logger(__name__)


@dataclass
class GoogleTTSConfig:
    voice_name: str = "ko-KR-Neural2-A"
    language_code: str = "ko-KR"
    sample_rate_hz: int = 22050
    speaking_rate: float = 1.0
    pitch: float = 0.0


class GoogleTTSBackend(TTSBackend):
    name = "google-cloud-tts"
    supported_input_modes = frozenset({"raw", "g2p_pron"})

    def __init__(self, config: GoogleTTSConfig | None = None) -> None:
        self.config = config or GoogleTTSConfig()
        self._client = None
        self._texttospeech = None  # module handle for constants (VoiceSelectionParams, etc.)

    @property
    def version(self) -> str:
        try:
            # google-cloud-texttospeech does not expose a clean __version__.
            # We rely on distribution metadata to stay grep-able in reports.
            import importlib.metadata as md

            import google.cloud.texttospeech as tts  # noqa: F401

            return f"google-cloud-texttospeech:{md.version('google-cloud-texttospeech')}"
        except Exception as e:
            logger.debug(
                "google-cloud-texttospeech version lookup failed",
                extra={
                    "backend": self.name,
                    "package": "google-cloud-texttospeech",
                    "error_type": type(e).__name__,
                },
            )
            return "google-cloud-texttospeech:unknown"

    def _ensure_client(self):
        if self._client is not None:
            return self._client
        try:
            from google.cloud import texttospeech
        except ImportError as e:  # pragma: no cover — runtime only
            logger.error(
                "Google TTS init failed — missing dependency",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "missing_package": "google-cloud-texttospeech",
                    "error_type": type(e).__name__,
                },
            )
            raise ImportError(
                "google-cloud-texttospeech is required. Install with: uv sync --extra api-google"
            ) from e
        secrets = TTSSecrets()
        creds = secrets.require("google_application_credentials")
        os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", creds)
        self._texttospeech = texttospeech
        self._client = texttospeech.TextToSpeechClient()
        logger.info(
            "Google TTS client initialized",
            extra={
                "backend": self.name,
                "voice_name": self.config.voice_name,
                "language_code": self.config.language_code,
            },
        )
        return self._client

    def synthesize(
        self,
        text: str,
        *,
        input_mode: InputMode,
        voice_id: str | None = None,
    ) -> bytes:
        self._check_mode(input_mode)
        client = self._ensure_client()
        tts = self._texttospeech

        synthesis_input = tts.SynthesisInput(text=text)
        voice = tts.VoiceSelectionParams(
            language_code=self.config.language_code,
            name=voice_id or self.config.voice_name,
        )
        audio_config = tts.AudioConfig(
            audio_encoding=tts.AudioEncoding.LINEAR16,
            sample_rate_hertz=self.config.sample_rate_hz,
            speaking_rate=self.config.speaking_rate,
            pitch=self.config.pitch,
        )
        try:
            response = client.synthesize_speech(
                input=synthesis_input,
                voice=voice,
                audio_config=audio_config,
            )
        except Exception as e:
            logger.warning(
                "Google TTS synthesis failed",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "voice_name": voice_id or self.config.voice_name,
                    "language_code": self.config.language_code,
                    "text_length": len(text),
                    "error_type": type(e).__name__,
                },
            )
            raise BackendError(f"Google TTS synthesis failed: {e}") from e
        return response.audio_content

    def close(self) -> None:
        # google-cloud-texttospeech client does not need explicit teardown.
        self._client = None
