"""Kafka transport — message handler 단위.

실 Kafka broker 없이 ``_handle_message`` 의 동작만 검증.
- 정상 페이로드 → transcribe 호출 → publish(whisper_response).
- audio 누락 / base64 깨짐 → 에러 응답 publish (silent drop 금지).
- 모델 예외 → 에러 응답 publish.
- requestId 미포함 → 새 UUID 발급 후 echo.
"""

from __future__ import annotations

import asyncio
import base64

import pytest


def _b64_silent_audio(n_bytes: int = 32) -> str:
    return base64.b64encode(b"\x00" * n_bytes).decode("ascii")


@pytest.fixture
def kafka_worker(monkeypatch):
    """transports.kafka_worker 를 깨끗한 mock 환경에서 import."""
    # warmup 회피.
    monkeypatch.setenv("RUNPOD_SKIP_WARMUP", "1")

    import app.transports.kafka_worker as kw

    published: list[tuple[str, dict]] = []

    async def fake_publish(topic, message):
        published.append((topic, dict(message)))

    monkeypatch.setattr(kw, "publish", fake_publish)
    return kw, published


def _run(coro):
    return asyncio.run(coro)


class TestHandleMessage:
    def test_happy_path_publishes_text(self, kafka_worker, monkeypatch):
        kw, published = kafka_worker
        from app.core import whisper_service

        async def fake_transcribe_bytes(audio_bytes, **kwargs):
            assert audio_bytes == b"\x00" * 32
            return whisper_service.TranscriptionResult(
                text="안녕하세요",
                language=kwargs.get("language") or "ko",
                duration_seconds=1.0,
                segments=None,
                model_id="mock",
            )

        monkeypatch.setattr(
            kw.whisper_service, "transcribe_bytes", fake_transcribe_bytes
        )

        payload = {
            "jobId": "job-1",
            "requestId": "rid-1",
            "audio": _b64_silent_audio(),
            "language": "ko",
        }
        _run(kw._handle_message(payload))

        assert len(published) == 1
        topic, msg = published[0]
        assert topic == kw.settings.kafka_whisper_response_topic
        assert msg["jobId"] == "job-1"
        assert msg["requestId"] == "rid-1"
        assert msg["text"] == "안녕하세요"
        assert msg["language"] == "ko"
        assert msg["duration"] == 1.0
        assert msg["model"] == "mock"
        assert "segments" not in msg  # return_segments=False 기본
        assert msg.get("error") is None

    def test_missing_request_id_minted(self, kafka_worker, monkeypatch):
        kw, published = kafka_worker
        from app.core import whisper_service

        async def fake_transcribe_bytes(audio_bytes, **kwargs):
            return whisper_service.TranscriptionResult(
                text="hi", language="ko", duration_seconds=0.5, model_id="mock"
            )

        monkeypatch.setattr(
            kw.whisper_service, "transcribe_bytes", fake_transcribe_bytes
        )

        payload = {
            "jobId": "job-2",
            "audio": _b64_silent_audio(),
        }
        _run(kw._handle_message(payload))

        assert len(published) == 1
        _, msg = published[0]
        # 새 UUID 발급 — 형태만 확인.
        assert msg["requestId"]
        assert isinstance(msg["requestId"], str)
        assert len(msg["requestId"]) >= 8

    def test_missing_audio_publishes_error(self, kafka_worker, monkeypatch):
        kw, published = kafka_worker

        called = {"n": 0}

        async def should_not_be_called(*a, **kw):
            called["n"] += 1
            raise AssertionError("should not call transcribe")

        monkeypatch.setattr(
            kw.whisper_service, "transcribe_bytes", should_not_be_called
        )

        payload = {"jobId": "job-3", "requestId": "rid-3"}
        _run(kw._handle_message(payload))

        # 모델 호출 없이 에러 응답만 발행.
        assert called["n"] == 0
        assert len(published) == 1
        _, msg = published[0]
        assert msg["jobId"] == "job-3"
        assert msg["requestId"] == "rid-3"
        assert msg["text"] == ""
        assert msg["error"] is not None
        assert "invalid" in msg["error"].lower() or "audio" in msg["error"].lower()

    def test_invalid_base64_publishes_error(self, kafka_worker, monkeypatch):
        kw, published = kafka_worker

        async def should_not_be_called(*a, **kw):
            raise AssertionError("should not call transcribe")

        monkeypatch.setattr(
            kw.whisper_service, "transcribe_bytes", should_not_be_called
        )

        payload = {
            "jobId": "job-4",
            "requestId": "rid-4",
            "audio": 123,  # non-string → validation fail
        }
        _run(kw._handle_message(payload))

        assert len(published) == 1
        _, msg = published[0]
        assert msg["error"] is not None

    def test_model_failure_publishes_error(self, kafka_worker, monkeypatch):
        kw, published = kafka_worker

        async def fake_transcribe_bytes(audio_bytes, **kwargs):
            raise RuntimeError("CUDA OOM")

        monkeypatch.setattr(
            kw.whisper_service, "transcribe_bytes", fake_transcribe_bytes
        )

        payload = {
            "jobId": "job-5",
            "requestId": "rid-5",
            "audio": _b64_silent_audio(),
        }
        _run(kw._handle_message(payload))

        assert len(published) == 1
        _, msg = published[0]
        assert msg["jobId"] == "job-5"
        assert msg["requestId"] == "rid-5"
        assert msg["text"] == ""
        assert msg["error"] == "model_error"

    def test_decode_failure_publishes_error(self, kafka_worker, monkeypatch):
        kw, published = kafka_worker

        async def fake_transcribe_bytes(audio_bytes, **kwargs):
            raise ValueError("empty audio")

        monkeypatch.setattr(
            kw.whisper_service, "transcribe_bytes", fake_transcribe_bytes
        )

        payload = {
            "jobId": "job-6",
            "requestId": "rid-6",
            "audio": _b64_silent_audio(),
        }
        _run(kw._handle_message(payload))

        assert len(published) == 1
        _, msg = published[0]
        assert msg["error"] is not None
        assert "decode_failed" in msg["error"]

    def test_return_segments_passes_through(self, kafka_worker, monkeypatch):
        kw, published = kafka_worker
        from app.core import whisper_service

        async def fake_transcribe_bytes(audio_bytes, **kwargs):
            assert kwargs.get("return_segments") is True
            return whisper_service.TranscriptionResult(
                text="hi",
                language="ko",
                duration_seconds=0.5,
                segments=[{"start": 0.0, "end": 0.5, "text": "hi"}],
                model_id="mock",
            )

        monkeypatch.setattr(
            kw.whisper_service, "transcribe_bytes", fake_transcribe_bytes
        )

        payload = {
            "jobId": "job-7",
            "requestId": "rid-7",
            "audio": _b64_silent_audio(),
            "returnSegments": True,
        }
        _run(kw._handle_message(payload))

        assert len(published) == 1
        _, msg = published[0]
        assert msg["segments"] == [{"start": 0.0, "end": 0.5, "text": "hi"}]
