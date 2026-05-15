"""Qwen3-TTS backend via Alibaba DashScope API.

Qwen3-TTS-Flash is a closed-source multilingual TTS accessed via DashScope's
`MultiModalConversation` interface. The response returns a signed URL to a
wav on Alibaba OSS (24h validity); this adapter fetches the bytes inline so
the runner can persist them under `outputs/tts_eval/`.

Korean voice: `Sohee` (the only documented Korean timbre as of 2026-04).

Install:
    uv pip install "dashscope>=1.20" requests

Secrets:
    BAREUN_TTS_DASHSCOPE_API_KEY=...  (from Alibaba Cloud Model Studio)
    # International (Singapore) users:
    BAREUN_TTS_DASHSCOPE_INTL=1       (optional; switches to dashscope-intl)
"""

from __future__ import annotations

from dataclasses import dataclass

from bareun_common.logging_util import get_logger
from bareun_tts.settings import TTSSecrets
from bareun_tts.synth import BackendError, InputMode, TTSBackend

logger = get_logger(__name__)


@dataclass
class QwenTTSConfig:
    model: str = "qwen3-tts-flash"
    voice: str = "Sohee"
    language_type: str = "Korean"


class QwenTTSBackend(TTSBackend):
    name = "qwen3-tts-flash"
    supported_input_modes = frozenset({"raw", "g2p_pron"})

    def __init__(self, config: QwenTTSConfig | None = None) -> None:
        self.config = config or QwenTTSConfig()
        self._dashscope = None
        self._requests = None
        self._api_key: str | None = None

    @property
    def version(self) -> str:
        try:
            import importlib.metadata as md

            return f"qwen3-tts:{self.config.model}:dashscope:{md.version('dashscope')}"
        except Exception as e:
            logger.debug(
                "dashscope version lookup failed",
                extra={
                    "backend": self.name,
                    "package": "dashscope",
                    "error_type": type(e).__name__,
                },
            )
            return f"qwen3-tts:{self.config.model}:dashscope:unknown"

    def _ensure_client(self):
        if self._dashscope is not None:
            return
        try:
            import dashscope
        except ImportError as e:  # pragma: no cover — runtime only
            logger.error(
                "Qwen3-TTS API init failed — missing dependency",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "missing_package": "dashscope",
                    "error_type": type(e).__name__,
                },
            )
            raise ImportError(
                "dashscope is required for Qwen3-TTS. Install with: uv pip install dashscope"
            ) from e
        try:
            import requests
        except ImportError as e:  # pragma: no cover
            logger.error(
                "Qwen3-TTS API init failed — missing dependency",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "missing_package": "requests",
                    "error_type": type(e).__name__,
                },
            )
            raise ImportError("requests is required to fetch Qwen3-TTS audio URLs") from e

        secrets = TTSSecrets()
        self._api_key = secrets.require("dashscope_api_key")
        if getattr(secrets, "dashscope_intl", None):
            dashscope.base_http_api_url = "https://dashscope-intl.aliyuncs.com/api/v1"
        self._dashscope = dashscope
        self._requests = requests
        logger.info(
            "Qwen3-TTS API client initialized",
            extra={
                "backend": self.name,
                "model": self.config.model,
                "voice": self.config.voice,
                "language_type": self.config.language_type,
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
        self._ensure_client()
        assert self._dashscope is not None and self._requests is not None

        try:
            response = self._dashscope.MultiModalConversation.call(
                model=self.config.model,
                api_key=self._api_key,
                text=text,
                voice=voice_id or self.config.voice,
                language_type=self.config.language_type,
                stream=False,
            )
        except Exception as e:
            logger.warning(
                "Qwen3-TTS API call failed",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "model": self.config.model,
                    "voice": voice_id or self.config.voice,
                    "text_length": len(text),
                    "error_type": type(e).__name__,
                },
            )
            raise BackendError(f"Qwen3-TTS call failed: {e}") from e

        status_code = getattr(response, "status_code", None)
        if status_code and status_code != 200:
            logger.warning(
                "Qwen3-TTS API returned non-200",
                extra={
                    "backend": self.name,
                    "status_code": int(status_code),
                    "model": self.config.model,
                },
            )
            raise BackendError(f"Qwen3-TTS call failed: status={status_code} resp={response}")

        url = _extract_audio_url(response)
        if not url:
            logger.warning(
                "Qwen3-TTS API response missing audio url",
                extra={
                    "backend": self.name,
                    "model": self.config.model,
                    "status_code": int(status_code) if status_code else None,
                },
            )
            raise BackendError(f"Qwen3-TTS response missing audio url: {response}")

        try:
            resp = self._requests.get(url, timeout=60)
            resp.raise_for_status()
        except Exception as e:
            logger.warning(
                "Qwen3-TTS audio URL download failed",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "model": self.config.model,
                    "error_type": type(e).__name__,
                },
            )
            raise BackendError(f"Qwen3-TTS audio download failed: {e}") from e
        return resp.content

    def close(self) -> None:
        self._dashscope = None
        self._requests = None
        self._api_key = None


def _extract_audio_url(response) -> str | None:
    """Pull the audio URL out of a DashScope MultiModalConversation response.

    DashScope has churned field names across versions; probe a few shapes.
    """
    try:
        output = response.output
    except AttributeError:
        output = response.get("output") if isinstance(response, dict) else None
    if output is None:
        return None

    audio = None
    if hasattr(output, "audio"):
        audio = output.audio
    elif isinstance(output, dict):
        audio = output.get("audio")

    if audio is None:
        choices = getattr(output, "choices", None) or (
            output.get("choices") if isinstance(output, dict) else None
        )
        if choices:
            first = choices[0]
            message = getattr(first, "message", None) or (
                first.get("message") if isinstance(first, dict) else None
            )
            if message is not None:
                content = getattr(message, "content", None) or (
                    message.get("content") if isinstance(message, dict) else None
                )
                if isinstance(content, list):
                    for item in content:
                        cand = (
                            item.get("audio")
                            if isinstance(item, dict)
                            else getattr(item, "audio", None)
                        )
                        if cand:
                            audio = cand
                            break

    if audio is None:
        return None
    if isinstance(audio, dict):
        return audio.get("url")
    return getattr(audio, "url", None)
