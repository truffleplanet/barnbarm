"""TTS service — Gemini API native TTS path.

Unit-tests the wrapper that sits between speech_router and Gemini. The
SDK call itself is stubbed; we pin (a) voice-id validation, (b) the WAV
header bytes, (c) the empty-text guard.

ai-service has no pytest-asyncio dependency, so async test cases drive
the coroutine via asyncio.run (matches test_whisper_client.py).
"""

from __future__ import annotations

import asyncio
import base64
import struct
from typing import Any

import pytest

from app.common.exceptions import AppException
from app.services import tts_service


def _run(coro):
    return asyncio.run(coro)


def _decode_wav_header(wav: bytes) -> dict[str, Any]:
    """Pull the salient header fields out of a RIFF/WAV byte string."""
    assert wav[:4] == b"RIFF"
    assert wav[8:12] == b"WAVE"
    assert wav[12:16] == b"fmt "
    fmt_size = struct.unpack("<I", wav[16:20])[0]
    audio_format = struct.unpack("<H", wav[20:22])[0]
    channels = struct.unpack("<H", wav[22:24])[0]
    sample_rate = struct.unpack("<I", wav[24:28])[0]
    bits_per_sample = struct.unpack("<H", wav[34:36])[0]
    assert wav[36:40] == b"data"
    data_size = struct.unpack("<I", wav[40:44])[0]
    return {
        "fmt_size": fmt_size,
        "audio_format": audio_format,
        "channels": channels,
        "sample_rate": sample_rate,
        "bits_per_sample": bits_per_sample,
        "data_size": data_size,
        "payload": wav[44:],
    }


def test_wrap_pcm_as_wav_header_shape():
    """44-byte RIFF/WAV header + PCM payload, mono 16-bit @ 24kHz."""
    pcm = b"\x00\x01" * 100  # 200 bytes of PCM
    wav = tts_service._wrap_pcm_as_wav(pcm, sample_rate=24000)
    hdr = _decode_wav_header(wav)
    assert hdr["fmt_size"] == 16
    assert hdr["audio_format"] == 1  # PCM
    assert hdr["channels"] == 1
    assert hdr["sample_rate"] == 24000
    assert hdr["bits_per_sample"] == 16
    assert hdr["data_size"] == len(pcm)
    assert hdr["payload"] == pcm


def test_synthesize_rejects_empty_text():
    with pytest.raises(AppException) as exc:
        _run(tts_service.synthesize(text="   ", voice_id="Kore"))
    assert exc.value.code == "TTS_EMPTY_TEXT"
    assert exc.value.status_code == 400


def test_synthesize_rejects_unknown_voice():
    with pytest.raises(AppException) as exc:
        _run(tts_service.synthesize(text="안녕하세요", voice_id="UnknownVoice"))
    assert exc.value.code == "TTS_UNKNOWN_VOICE"
    assert exc.value.status_code == 400


def test_synthesize_happy_path_returns_wav_base64(monkeypatch):
    """Stubbed Gemini returns 200 bytes of PCM @ 24kHz; result wraps it."""
    fake_pcm = b"\x12\x34" * 100  # 200 bytes
    captured: dict[str, Any] = {}

    async def fake_synthesize_tts(*, text: str, voice_name: str, model: str = "gemini-2.5-flash-preview-tts"):
        captured["text"] = text
        captured["voice_name"] = voice_name
        captured["model"] = model
        return fake_pcm, "audio/L16;rate=24000", 24000

    monkeypatch.setattr(tts_service, "synthesize_tts", fake_synthesize_tts)

    result = _run(tts_service.synthesize(text="안녕하세요", voice_id="Kore"))
    assert result.mime == "audio/wav"
    assert result.sampleRate == 24000
    assert result.voiceId == "Kore"

    wav = base64.b64decode(result.audioBase64)
    hdr = _decode_wav_header(wav)
    assert hdr["sample_rate"] == 24000
    assert hdr["channels"] == 1
    assert hdr["data_size"] == len(fake_pcm)
    assert hdr["payload"] == fake_pcm
    assert captured["voice_name"] == "Kore"
    assert captured["text"] == "안녕하세요"


def test_synthesize_strips_surrounding_whitespace(monkeypatch):
    captured: dict[str, Any] = {}

    async def fake_synthesize_tts(*, text: str, voice_name: str, model: str = "gemini-2.5-flash-preview-tts"):
        captured["text"] = text
        return b"\x00\x00", "audio/L16;rate=24000", 24000

    monkeypatch.setattr(tts_service, "synthesize_tts", fake_synthesize_tts)
    _run(tts_service.synthesize(text="  hello  ", voice_id="Kore"))
    assert captured["text"] == "hello"


def test_voice_catalog_is_non_empty():
    # 안전망 — FE/.../voice-context.tsx 와 sync 가 깨지지 않도록.
    assert "Kore" in tts_service.ALLOWED_VOICE_IDS
    assert "Puck" in tts_service.ALLOWED_VOICE_IDS
    assert len(tts_service.ALLOWED_VOICE_IDS) >= 2
