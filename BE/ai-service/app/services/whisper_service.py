import asyncio
import io
from functools import lru_cache

from faster_whisper import WhisperModel

from app.config.settings import settings


@lru_cache(maxsize=1)
def _get_whisper_model() -> WhisperModel:
    return WhisperModel(
        settings.whisper_model_size,
        device=settings.whisper_device,
        compute_type=settings.whisper_compute_type,
    )


def _transcribe_sync(audio_bytes: bytes) -> str:
    model = _get_whisper_model()
    segments, _ = model.transcribe(
        io.BytesIO(audio_bytes),
        language=settings.whisper_language,
    )
    return "".join(segment.text for segment in segments).strip()


async def transcribe(audio_bytes: bytes) -> str:
    """
    Whisper 기반으로 반환 메서드
    :param audio_bytes:
    :return:
    """
    return await asyncio.to_thread(_transcribe_sync, audio_bytes)
