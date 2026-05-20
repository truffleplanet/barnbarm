"""google_genai_client.synthesize_tts — empty-response retry behaviour.

Reproduces the known Gemini TTS preview bug (HTTP 200 with an empty
candidate / no audio part, finish_reason usually OTHER) and pins that the
client retries and only 502s after every attempt is empty. The genai SDK
client is faked so no API key or network is needed.

ai-service has no pytest-asyncio dependency, so async cases drive the
coroutine via asyncio.run (matches test_tts_service.py).
"""

from __future__ import annotations

import asyncio

import pytest

from app.common.exceptions import AppException
from app.services import google_genai_client as gc


class _FakeBlob:
    def __init__(self, data: bytes | None, mime_type: str | None) -> None:
        self.data = data
        self.mime_type = mime_type


class _FakePart:
    def __init__(self, *, inline_data: _FakeBlob | None = None, text: str | None = None) -> None:
        self.inline_data = inline_data
        self.text = text
        self.thought = None


class _FakeContent:
    def __init__(self, parts: list[_FakePart]) -> None:
        self.parts = parts


class _FakeCandidate:
    def __init__(self, parts: list[_FakePart], finish_reason: str = "STOP") -> None:
        self.content = _FakeContent(parts)
        self.finish_reason = finish_reason
        self.finish_message = None


class _FakeResponse:
    def __init__(self, candidates: list[_FakeCandidate]) -> None:
        self.candidates = candidates


def _audio_response() -> _FakeResponse:
    blob = _FakeBlob(b"\x12\x34", "audio/L16;rate=24000")
    return _FakeResponse([_FakeCandidate([_FakePart(inline_data=blob)])])


def _empty_response() -> _FakeResponse:
    # HTTP 200 but no audio — finish_reason OTHER, empty parts (the known bug).
    return _FakeResponse([_FakeCandidate([], finish_reason="OTHER")])


class _FakeModels:
    def __init__(self, responses: list[_FakeResponse]) -> None:
        self._responses = list(responses)
        self.calls = 0

    async def generate_content(self, **_kwargs):  # noqa: ANN003
        response = self._responses[self.calls]
        self.calls += 1
        return response


class _FakeAio:
    def __init__(self, models: _FakeModels) -> None:
        self.models = models


class _FakeClient:
    def __init__(self, responses: list[_FakeResponse]) -> None:
        self.aio = _FakeAio(_FakeModels(responses))


def test_synthesize_tts_retries_then_succeeds(monkeypatch):
    """First call empty (bug), second returns audio → retried, audio returned."""
    client = _FakeClient([_empty_response(), _audio_response()])
    monkeypatch.setattr(gc, "get_genai_client", lambda: client)

    data, mime, rate = asyncio.run(gc.synthesize_tts(text="안녕하세요", voice_name="Puck"))

    assert data == b"\x12\x34"
    assert rate == 24000
    assert mime == "audio/L16;rate=24000"
    assert client.aio.models.calls == 2  # one retry


def test_synthesize_tts_raises_502_when_all_attempts_empty(monkeypatch):
    """Every attempt empty → 502 AI_TTS_EMPTY_RESPONSE after max_attempts calls."""
    client = _FakeClient([_empty_response(), _empty_response(), _empty_response()])
    monkeypatch.setattr(gc, "get_genai_client", lambda: client)

    with pytest.raises(AppException) as exc:
        asyncio.run(gc.synthesize_tts(text="안녕하세요", voice_name="Puck", max_attempts=3))

    assert exc.value.status_code == 502
    assert exc.value.code == "AI_TTS_EMPTY_RESPONSE"
    assert client.aio.models.calls == 3


def test_synthesize_tts_finds_audio_in_non_first_part(monkeypatch):
    """Audio not in parts[0] (text part prepended) is still extracted."""
    blob = _FakeBlob(b"\xAB\xCD", "audio/pcm;rate=24000")
    response = _FakeResponse(
        [_FakeCandidate([_FakePart(text="..."), _FakePart(inline_data=blob)])]
    )
    client = _FakeClient([response])
    monkeypatch.setattr(gc, "get_genai_client", lambda: client)

    data, _mime, rate = asyncio.run(gc.synthesize_tts(text="안녕하세요", voice_name="Kore"))

    assert data == b"\xAB\xCD"
    assert rate == 24000
    assert client.aio.models.calls == 1


def test_synthesize_tts_retries_on_server_error(monkeypatch):
    """Transient 5xx (the docs' 'text instead of audio → 500') is retried."""
    from google.genai.errors import ServerError

    class _ServerErrThenAudio:
        def __init__(self) -> None:
            self.calls = 0

        async def generate_content(self, **_kwargs):  # noqa: ANN003
            self.calls += 1
            if self.calls == 1:
                raise ServerError(
                    503,
                    {"error": {"code": 503, "message": "overloaded", "status": "UNAVAILABLE"}},
                )
            return _audio_response()

    models = _ServerErrThenAudio()
    client = _FakeClient([])
    client.aio = _FakeAio(models)
    monkeypatch.setattr(gc, "get_genai_client", lambda: client)

    data, _mime, rate = asyncio.run(gc.synthesize_tts(text="안녕하세요", voice_name="Puck"))

    assert data == b"\x12\x34"
    assert rate == 24000
    assert models.calls == 2  # retried after the 503


def test_synthesize_tts_does_not_retry_4xx(monkeypatch):
    """A non-429 client error (4xx) propagates without retry."""
    from google.genai.errors import ClientError

    class _Raise400:
        def __init__(self) -> None:
            self.calls = 0

        async def generate_content(self, **_kwargs):  # noqa: ANN003
            self.calls += 1
            raise ClientError(
                400,
                {"error": {"code": 400, "message": "bad request", "status": "INVALID_ARGUMENT"}},
            )

    models = _Raise400()
    client = _FakeClient([])
    client.aio = _FakeAio(models)
    monkeypatch.setattr(gc, "get_genai_client", lambda: client)

    with pytest.raises(ClientError):
        asyncio.run(gc.synthesize_tts(text="안녕하세요", voice_name="Puck"))

    assert models.calls == 1  # not retried
