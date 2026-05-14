import asyncio
import io
import logging
import time
import wave
from functools import lru_cache

from faster_whisper import WhisperModel
from prometheus_client import Histogram

from app.config.settings import settings

logger = logging.getLogger(__name__)

_LATENCY_BUCKETS = (0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 13.0, 21.0)
_RTF_BUCKETS = (0.05, 0.1, 0.15, 0.25, 0.4, 0.6, 1.0, 1.5, 2.5, 4.0, 8.0)

_whisper_latency_seconds = Histogram(
    "whisper_transcribe_latency_seconds",
    "Wall-clock latency of a Whisper transcribe call.",
    labelnames=("device", "model_size"),
    buckets=_LATENCY_BUCKETS,
)
_whisper_audio_seconds = Histogram(
    "whisper_audio_duration_seconds",
    "Duration of the input audio passed to Whisper, in seconds.",
    buckets=(0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 13.0, 21.0, 34.0),
)
_whisper_rtf = Histogram(
    "whisper_realtime_factor",
    "Wall-clock latency divided by audio duration (lower is faster).",
    labelnames=("device", "model_size"),
    buckets=_RTF_BUCKETS,
)


@lru_cache(maxsize=1)
def _get_whisper_model() -> WhisperModel:
    return WhisperModel(
        settings.whisper_model_size,
        device=settings.whisper_device,
        compute_type=settings.whisper_compute_type,
    )


def _audio_duration_seconds(audio_bytes: bytes) -> float | None:
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wav:
            frames = wav.getnframes()
            rate = wav.getframerate()
            if rate <= 0:
                return None
            return frames / float(rate)
    except (wave.Error, EOFError):
        return None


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
    device = settings.whisper_device
    model_size = settings.whisper_model_size
    audio_duration = _audio_duration_seconds(audio_bytes)

    started = time.perf_counter()
    try:
        result = await asyncio.to_thread(_transcribe_sync, audio_bytes)
    except Exception:
        elapsed = time.perf_counter() - started
        logger.exception(
            "whisper_transcribe_failed",
            extra={
                "whisper_device": device,
                "whisper_model_size": model_size,
                "audio_bytes": len(audio_bytes),
                "audio_seconds": audio_duration,
                "elapsed_seconds": round(elapsed, 4),
            },
        )
        raise

    elapsed = time.perf_counter() - started
    _whisper_latency_seconds.labels(device=device, model_size=model_size).observe(elapsed)
    if audio_duration is not None and audio_duration > 0:
        _whisper_audio_seconds.observe(audio_duration)
        _whisper_rtf.labels(device=device, model_size=model_size).observe(elapsed / audio_duration)

    logger.info(
        "whisper_transcribe",
        extra={
            "whisper_device": device,
            "whisper_model_size": model_size,
            "audio_bytes": len(audio_bytes),
            "audio_seconds": round(audio_duration, 4) if audio_duration is not None else None,
            "elapsed_seconds": round(elapsed, 4),
            "rtf": round(elapsed / audio_duration, 4)
            if audio_duration and audio_duration > 0
            else None,
            "chars": len(result),
        },
    )
    return result
