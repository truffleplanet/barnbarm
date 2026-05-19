"""/v1/transcribe HTTP endpoint — 모델 mock + multipart 흐름 검증.

실 모델 로드를 회피하기 위해 ``whisper_service.transcribe_bytes`` 를 monkeypatch.
"""

from __future__ import annotations

import io
import wave

import pytest
from fastapi.testclient import TestClient


def _make_silent_wav(duration_seconds: float = 1.0) -> bytes:
    sr = 16_000
    n = int(sr * duration_seconds)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"\x00\x00" * n)
    return buf.getvalue()


@pytest.fixture
def client(monkeypatch):
    """warmup 우회한 TestClient."""
    monkeypatch.setenv("RUNPOD_SKIP_WARMUP", "1")
    # warmup 도 monkeypatch — 어차피 RUNPOD_SKIP_WARMUP 가 충분하지만
    # import 시점에 settings cache 가 박혀 있을 가능성을 차단.
    from app.core import whisper_service as ws
    monkeypatch.setattr(ws, "get_model", lambda: _noop_async())

    from app.main import app

    return TestClient(app)


async def _noop_async():
    return None


def test_transcribe_endpoint_returns_payload(client, monkeypatch):
    from app.core import whisper_service as ws

    async def fake_transcribe_bytes(audio_bytes, **kwargs):
        return ws.TranscriptionResult(
            text="안녕하세요",
            language=kwargs.get("language") or "ko",
            duration_seconds=1.0,
            segments=None,
            model_id="mock",
        )

    monkeypatch.setattr(
        "app.api.routes.transcribe.transcribe_bytes", fake_transcribe_bytes
    )

    wav_bytes = _make_silent_wav()
    resp = client.post(
        "/v1/transcribe",
        files={"audio": ("sample.wav", wav_bytes, "audio/wav")},
        data={"language": "ko"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["text"] == "안녕하세요"
    assert body["language"] == "ko"
    assert body["duration"] == 1.0
    assert body["model"] == "mock"
    assert "segments" not in body  # return_segments=False 기본


def test_transcribe_empty_audio_rejected(client, monkeypatch):
    from app.core import whisper_service as ws

    async def _should_not_be_called(*a, **kw):
        raise AssertionError("should not reach service layer")

    monkeypatch.setattr(
        "app.api.routes.transcribe.transcribe_bytes", _should_not_be_called
    )

    # FastAPI multipart 가 파일 자체는 받지만 길이 0 → 400.
    resp = client.post(
        "/v1/transcribe",
        files={"audio": ("empty.wav", b"", "audio/wav")},
    )
    assert resp.status_code == 400
    assert "empty" in resp.text.lower()


def test_transcribe_invalid_audio_returns_400(client, monkeypatch):
    async def fake(*a, **kw):
        raise ValueError("decode failed")

    monkeypatch.setattr("app.api.routes.transcribe.transcribe_bytes", fake)
    resp = client.post(
        "/v1/transcribe",
        files={"audio": ("x.wav", b"junkjunk", "audio/wav")},
    )
    assert resp.status_code == 400
    assert "decode" in resp.text.lower()


def test_health_endpoints(client):
    assert client.get("/actuator/health").json() == {"status": "UP"}
    assert client.get("/actuator/live").json() == {"status": "UP"}
    ready = client.get("/actuator/ready").json()
    assert ready["status"] in {"UP", "STARTING"}


def test_metrics_endpoint(client):
    resp = client.get("/metrics")
    assert resp.status_code == 200
    # prometheus text exposition format starts with `# HELP` / `# TYPE`.
    assert b"whisper_worker" in resp.content or resp.content.startswith(b"#")
