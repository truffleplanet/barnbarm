"""Server-side TTS via Gemini API.

Sits between speech_router.audio_handler and google_genai_client.synthesize_tts.
Responsibilities:

* Voice id allow-list — only Gemini prebuilt voice ids the FE catalog knows
  about are accepted; an unknown id 400s instead of silently falling back.
* PCM → RIFF/WAV wrapping — Gemini emits raw 16-bit LE PCM mono; FE expects
  a complete WAV file so AudioContext.decodeAudioData() works without
  additional reshape code.
* Result envelope — base64 string + sample rate + voice id mirrored back so
  FE caches per voice.

The FE-side Supertonic ONNX engine is untouched; the provider picks this
endpoint only when the selected voice id is from the Gemini catalog.
"""

from __future__ import annotations

import base64
import io
import struct

from app.common.exceptions import AppException
from app.models.speech import TTSAudioResult
from app.services.google_genai_client import synthesize_tts


# Gemini prebuilt voices — keep in sync with FE/.../lib/tts/voice-context.tsx.
# The FE only sends ids from this list, but we re-validate so a malicious
# client can't make us call Gemini with arbitrary strings.
ALLOWED_VOICE_IDS: frozenset[str] = frozenset(
    {
        "Kore",
        "Charon",
        "Puck",
        "Aoede",
        "Fenrir",
        "Leda",
        "Orus",
        "Zephyr",
    }
)


def _wrap_pcm_as_wav(pcm: bytes, *, sample_rate: int) -> bytes:
    """Wrap raw 16-bit LE mono PCM in a RIFF/WAV header.

    Single channel, 16-bit, ``sample_rate`` Hz, signed little-endian — the
    exact shape ``google_genai_client.synthesize_tts`` returns. The 44-byte
    header is hand-built so we avoid pulling ``wave``/``soundfile`` as a
    runtime dep for what is essentially a constant prefix.
    """
    n_channels = 1
    bits_per_sample = 16
    byte_rate = sample_rate * n_channels * bits_per_sample // 8
    block_align = n_channels * bits_per_sample // 8
    data_size = len(pcm)
    riff_size = 36 + data_size

    buf = io.BytesIO()
    buf.write(b"RIFF")
    buf.write(struct.pack("<I", riff_size))
    buf.write(b"WAVE")
    # fmt chunk
    buf.write(b"fmt ")
    buf.write(struct.pack("<I", 16))  # fmt chunk size
    buf.write(struct.pack("<H", 1))  # PCM format
    buf.write(struct.pack("<H", n_channels))
    buf.write(struct.pack("<I", sample_rate))
    buf.write(struct.pack("<I", byte_rate))
    buf.write(struct.pack("<H", block_align))
    buf.write(struct.pack("<H", bits_per_sample))
    # data chunk
    buf.write(b"data")
    buf.write(struct.pack("<I", data_size))
    buf.write(pcm)
    return buf.getvalue()


async def synthesize(text: str, voice_id: str) -> TTSAudioResult:
    """End-to-end synthesize: validate → Gemini → WAV wrap → base64."""
    stripped = text.strip()
    if not stripped:
        raise AppException(
            code="TTS_EMPTY_TEXT",
            message="합성할 텍스트가 비어 있어요.",
            status_code=400,
        )
    if voice_id not in ALLOWED_VOICE_IDS:
        raise AppException(
            code="TTS_UNKNOWN_VOICE",
            message=f"지원하지 않는 음성 ID 입니다: {voice_id}",
            status_code=400,
        )

    pcm, _mime, sample_rate = await synthesize_tts(
        text=stripped,
        voice_name=voice_id,
    )
    wav = _wrap_pcm_as_wav(pcm, sample_rate=sample_rate)
    return TTSAudioResult(
        audioBase64=base64.b64encode(wav).decode("ascii"),
        mime="audio/wav",
        sampleRate=sample_rate,
        voiceId=voice_id,
    )


__all__ = [
    "ALLOWED_VOICE_IDS",
    "synthesize",
    "_wrap_pcm_as_wav",
]
