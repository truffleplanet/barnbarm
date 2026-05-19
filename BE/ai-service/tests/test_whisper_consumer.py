"""Track Q — whisper_response Kafka consumer handler 회귀.

``_handle_whisper_message`` 가 페이로드를 whisper_service 의 in-memory
pending cache 로 전달하는지 검증. 실 broker 없이 핸들러만 단독 호출.
"""

from __future__ import annotations

import asyncio
import importlib


def _run(coro):
    return asyncio.run(coro)


def _reload_modules():
    import app.config.settings as cfg
    importlib.reload(cfg)
    cfg.get_settings.cache_clear()

    import app.services.whisper_service as ws
    importlib.reload(ws)

    import app.kafka.consumer as consumer
    importlib.reload(consumer)

    return consumer, ws


class TestHandleWhisperMessage:
    def test_payload_routed_to_whisper_service_cache(self):
        consumer, ws = _reload_modules()
        # transcribe()는 호출하지 않고 직접 event를 등록한 다음 핸들러를 통해
        # 페이로드가 들어오는지만 확인.
        event = ws._register_pending("job-1")
        assert not event.is_set()

        payload = {
            "jobId": "job-1",
            "requestId": "rid-1",
            "text": "안녕",
            "duration": 1.0,
            "language": "ko",
        }
        _run(consumer._handle_whisper_message(payload))

        assert event.is_set()
        assert ws._pending_responses["job-1"]["text"] == "안녕"
        # 정리.
        ws._discard_pending("job-1")

    def test_missing_job_id_is_skipped(self):
        consumer, ws = _reload_modules()
        # jobId 없는 페이로드 — 그냥 drop. 예외 없이 통과.
        _run(consumer._handle_whisper_message({"text": "noid"}))
        # 등록된 이벤트가 없으니 캐시 변화 없음.
        assert ws._pending_responses == {}

    def test_unknown_job_id_is_dropped_quietly(self):
        consumer, ws = _reload_modules()
        # 등록 안된 jobId — silent drop.
        _run(
            consumer._handle_whisper_message(
                {"jobId": "unknown", "text": "ok", "duration": 0.5}
            )
        )
        assert ws._pending_responses == {}
        assert ws._pending_events == {}

    def test_error_response_propagates(self):
        consumer, ws = _reload_modules()
        event = ws._register_pending("job-err")
        payload = {
            "jobId": "job-err",
            "text": "",
            "language": "ko",
            "duration": 0.0,
            "error": "model_error",
        }
        _run(consumer._handle_whisper_message(payload))
        assert event.is_set()
        assert ws._pending_responses["job-err"]["error"] == "model_error"
        ws._discard_pending("job-err")
