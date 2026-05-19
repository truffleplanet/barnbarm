"""ai-service whisper_service — Kafka 클라이언트 회귀 단위 (Track Q).

Track Q (2026-05-19): HTTP/WS 클라이언트가 Kafka publisher + polling
패턴으로 영구 전환. 핵심 회귀:

* publish 성공 + worker 가 ``whisper_response`` 를 deliver → transcribe()
  가 ``text`` 를 strip 해서 반환.
* worker 가 ``error`` 채운 응답 → ``WhisperWorkerError`` raise.
* publish 자체가 실패 (broker 도달 불가) → ``WhisperWorkerError`` raise.
* timeout — worker 가 응답하지 않으면 ``WhisperWorkerError`` raise (silent
  빈 문자열 반환 금지, 트랙 K 약속 보존).

이 패키지는 pytest-asyncio 의존이 없으므로 기존 패턴 (asyncio.run) 유지.
"""

from __future__ import annotations

import asyncio
import importlib
import io
import wave

import pytest


def _run(coro):
    return asyncio.run(coro)


def _silent_wav(duration_s: float = 1.0) -> bytes:
    sr = 16_000
    n = int(sr * duration_s)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"\x00\x00" * n)
    return buf.getvalue()


def _reload_service():
    """settings + service 를 새로 reload — pending-event dict 가 깨끗하게
    리셋되도록.
    """
    import app.config.settings as cfg
    importlib.reload(cfg)
    cfg.get_settings.cache_clear()

    import app.services.whisper_service as ws
    importlib.reload(ws)
    return ws


class TestTranscribeHappyPath:
    def test_returns_text_from_worker(self, monkeypatch):
        ws = _reload_service()

        captured: dict = {}

        async def fake_publish(topic, message):
            # 첫 publish 시 즉시 응답 deliver (실 worker 의 round-trip 모방).
            assert topic == ws.settings.kafka_topics.whisper_request
            captured["topic"] = topic
            captured["jobId"] = message["jobId"]
            captured["language"] = message["language"]
            captured["audio_len"] = len(message["audio"])
            ws.deliver_response(
                message["jobId"],
                {
                    "jobId": message["jobId"],
                    "text": " 안녕하세요. ",
                    "language": "ko",
                    "duration": 1.5,
                    "model": "openai/whisper-small",
                },
            )

        monkeypatch.setattr(ws, "publish", fake_publish)
        text = _run(ws.transcribe(_silent_wav()))
        assert text == "안녕하세요."  # strip 적용
        assert captured["topic"] == ws.settings.kafka_topics.whisper_request
        assert captured["language"] == "ko"
        assert captured["audio_len"] > 0
        # 캐시는 비워져야 함.
        assert ws._pending_responses == {}
        assert ws._pending_events == {}

    def test_handles_empty_text(self, monkeypatch):
        ws = _reload_service()

        async def fake_publish(topic, message):
            ws.deliver_response(
                message["jobId"],
                {
                    "jobId": message["jobId"],
                    "text": "",
                    "duration": 0.5,
                    "language": "ko",
                },
            )

        monkeypatch.setattr(ws, "publish", fake_publish)
        text = _run(ws.transcribe(_silent_wav()))
        assert text == ""


class TestTranscribeErrors:
    def test_worker_error_raises(self, monkeypatch):
        ws = _reload_service()

        async def fake_publish(topic, message):
            ws.deliver_response(
                message["jobId"],
                {
                    "jobId": message["jobId"],
                    "text": "",
                    "language": "ko",
                    "duration": 0.0,
                    "error": "model_error",
                },
            )

        monkeypatch.setattr(ws, "publish", fake_publish)
        with pytest.raises(ws.WhisperWorkerError, match="model_error"):
            _run(ws.transcribe(_silent_wav()))

    def test_publish_failure_raises(self, monkeypatch):
        ws = _reload_service()

        async def fake_publish(topic, message):
            raise ConnectionError("kafka broker unavailable")

        monkeypatch.setattr(ws, "publish", fake_publish)
        with pytest.raises(ws.WhisperWorkerError, match="publish"):
            _run(ws.transcribe(_silent_wav()))

    def test_timeout_raises(self, monkeypatch):
        ws = _reload_service()
        # 타임아웃을 짧게.
        monkeypatch.setattr(ws.settings, "whisper_worker_timeout_s", 0.1)

        async def fake_publish(topic, message):
            # 응답 보내지 않음 — timeout 유도.
            return None

        monkeypatch.setattr(ws, "publish", fake_publish)
        with pytest.raises(ws.WhisperWorkerError, match="timed out"):
            _run(ws.transcribe(_silent_wav()))


class TestDeliverResponse:
    def test_unknown_job_id_is_dropped(self):
        ws = _reload_service()
        # 등록 안된 jobId 로 deliver — 조용히 무시.
        ws.deliver_response("unknown-job", {"jobId": "unknown-job", "text": "hi"})
        # 캐시 / 이벤트 어디에도 잔여 없음.
        assert ws._pending_responses == {}
        assert ws._pending_events == {}

    def test_pending_round_trip(self):
        ws = _reload_service()
        event = ws._register_pending("job-abc")
        assert not event.is_set()
        ws.deliver_response("job-abc", {"jobId": "job-abc", "text": "ok"})
        assert event.is_set()
        assert ws._pending_responses["job-abc"]["text"] == "ok"
        ws._discard_pending("job-abc")
        assert "job-abc" not in ws._pending_responses
        assert "job-abc" not in ws._pending_events


class TestCompatShims:
    """Track K 의 lifecycle shims (`_get_whisper_model`, `ping_worker`) 가
    Kafka 전환 후 noop 으로 동작 — caller 변경을 줄이기 위해 유지.
    """

    def test_get_whisper_model_is_noop(self):
        ws = _reload_service()
        assert ws._get_whisper_model() is None

    def test_ping_worker_always_true(self):
        ws = _reload_service()
        assert _run(ws.ping_worker()) is True
