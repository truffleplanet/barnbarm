"""ai-service whisper_service — worker HTTP client 회귀 단위.

Track K (2026-05-19): faster-whisper 인-프로세스 모델이 빠지고
``WHISPER_WORKER_URL`` 기반 HTTP 클라이언트로 전환됨. 핵심 회귀:

* WHISPER_WORKER_URL 미설정 시 ``_require_worker_url`` 가 hard fail
  (silent local fallback 금지 — 트랙 K 약속).
* 정상 200 응답 → text 추출.
* 5xx → 재시도 후 ``WhisperWorkerError``.
* 4xx → 즉시 ``WhisperWorkerError``.
* WS URL 도출 (HTTP scheme → WS scheme).

이 패키지는 pytest-asyncio 의존이 없으므로, 다른 ai-service 테스트 패턴
(예: test_speech_service.py) 과 동일하게 ``asyncio.run`` 직접 사용.
"""

from __future__ import annotations

import asyncio
import importlib
import io
import wave

import httpx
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


def _reload_service(monkeypatch, url: str | None):
    """settings + service 를 새 env 로 재로딩."""
    if url is None:
        monkeypatch.delenv("WHISPER_WORKER_URL", raising=False)
    else:
        monkeypatch.setenv("WHISPER_WORKER_URL", url)

    import app.config.settings as cfg
    importlib.reload(cfg)
    cfg.get_settings.cache_clear()

    import app.services.whisper_service as ws
    importlib.reload(ws)
    ws._http_client.cache_clear()
    return ws


def _install_mock_transport(ws_module, handler) -> None:
    """``ws._http_client`` 가 mock transport 를 쓰도록 패치."""
    client = httpx.AsyncClient(
        base_url=ws_module.settings.whisper_worker_url,
        transport=httpx.MockTransport(handler),
        timeout=httpx.Timeout(5.0),
    )
    ws_module._http_client.cache_clear()
    ws_module._http_client = lambda: client  # type: ignore[assignment]


class TestRequireWorkerUrl:
    def test_missing_url_raises_at_call_time(self, monkeypatch):
        ws = _reload_service(monkeypatch, None)
        # _get_whisper_model 은 부팅 시점에 호출 — RuntimeError.
        with pytest.raises(RuntimeError, match="WHISPER_WORKER_URL"):
            ws._get_whisper_model()

    def test_url_present_passes(self, monkeypatch):
        ws = _reload_service(monkeypatch, "https://pod.example.runpod.net")
        # 예외 없이 None 반환.
        assert ws._get_whisper_model() is None


class TestTranscribeHappyPath:
    def test_returns_text_from_worker(self, monkeypatch):
        ws = _reload_service(monkeypatch, "https://pod.example.runpod.net")

        def handler(request: httpx.Request) -> httpx.Response:
            assert request.method == "POST"
            assert request.url.path == "/v1/transcribe"
            return httpx.Response(
                200,
                json={
                    "text": " 안녕하세요. ",
                    "language": "ko",
                    "duration": 1.5,
                    "model": "openai/whisper-small",
                },
            )

        _install_mock_transport(ws, handler)
        text = _run(ws.transcribe(_silent_wav()))
        assert text == "안녕하세요."  # strip 적용

    def test_handles_empty_text(self, monkeypatch):
        ws = _reload_service(monkeypatch, "https://pod.example.runpod.net")

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"text": "", "duration": 0.5})

        _install_mock_transport(ws, handler)
        text = _run(ws.transcribe(_silent_wav()))
        assert text == ""


class TestTranscribeErrors:
    def test_5xx_retries_then_raises(self, monkeypatch):
        ws = _reload_service(monkeypatch, "https://pod.example.runpod.net")
        monkeypatch.setattr(ws.settings, "whisper_worker_retries", 1)

        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(503, text="overload")

        _install_mock_transport(ws, handler)
        with pytest.raises(ws.WhisperWorkerError, match="503"):
            _run(ws.transcribe(_silent_wav()))
        # 1 회 + 재시도 1 회 = 총 2 회.
        assert calls["n"] == 2

    def test_4xx_does_not_retry(self, monkeypatch):
        ws = _reload_service(monkeypatch, "https://pod.example.runpod.net")
        monkeypatch.setattr(ws.settings, "whisper_worker_retries", 3)

        calls = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            return httpx.Response(400, text="bad audio")

        _install_mock_transport(ws, handler)
        with pytest.raises(ws.WhisperWorkerError, match="400"):
            _run(ws.transcribe(_silent_wav()))
        assert calls["n"] == 1  # 4xx 는 재시도 없음

    def test_network_error_raises_worker_error(self, monkeypatch):
        ws = _reload_service(monkeypatch, "https://pod.example.runpod.net")
        monkeypatch.setattr(ws.settings, "whisper_worker_retries", 0)

        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("no route to host")

        _install_mock_transport(ws, handler)
        with pytest.raises(ws.WhisperWorkerError, match="network"):
            _run(ws.transcribe(_silent_wav()))


class TestWsUrlResolution:
    def test_https_becomes_wss(self, monkeypatch):
        ws = _reload_service(monkeypatch, "https://pod-id-8004.proxy.runpod.net")
        assert (
            ws._ws_transcribe_url()
            == "wss://pod-id-8004.proxy.runpod.net/v1/transcribe-ws"
        )

    def test_http_becomes_ws(self, monkeypatch):
        ws = _reload_service(monkeypatch, "http://localhost:8004")
        assert ws._ws_transcribe_url() == "ws://localhost:8004/v1/transcribe-ws"

    def test_explicit_ws_url_wins(self, monkeypatch):
        monkeypatch.setenv("WHISPER_WORKER_WS_URL", "wss://custom.example.com/stt")
        ws = _reload_service(monkeypatch, "https://pod.example.runpod.net")
        assert (
            ws._ws_transcribe_url() == "wss://custom.example.com/stt/v1/transcribe-ws"
        )


class TestPingWorker:
    def test_ping_true_on_200(self, monkeypatch):
        ws = _reload_service(monkeypatch, "https://pod.example.runpod.net")

        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.path == "/actuator/health"
            return httpx.Response(200, json={"status": "UP"})

        _install_mock_transport(ws, handler)
        assert _run(ws.ping_worker()) is True

    def test_ping_false_on_5xx(self, monkeypatch):
        ws = _reload_service(monkeypatch, "https://pod.example.runpod.net")

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(503)

        _install_mock_transport(ws, handler)
        assert _run(ws.ping_worker()) is False
