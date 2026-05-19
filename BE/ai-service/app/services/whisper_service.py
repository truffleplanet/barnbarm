"""Whisper STT 호출 — RunPod GPU Pod (whisper-worker) Kafka 클라이언트.

Track Q (2026-05-19): 트랙 K가 HTTP/WS endpoint 로 도입한 path 를 영구
**Kafka 기반**으로 전환. RunPod Pod ID 변경 시마다 ``WHISPER_WORKER_URL``
을 EC2/Jenkins env 에 갱신해야 했던 운영 부담을 제거 — speech-worker /
conversation-worker 와 동일한 패턴 (outbound Kafka 만 사용) 으로 Pod 의
inbound port 의존이 사라짐.

운영 원칙:

* HTTP 클라이언트 / ``WHISPER_WORKER_URL`` 의존 제거.
* ai-service publish → ``whisper_request`` → worker consume → 추론 →
  ``whisper_response`` publish → ai-service consume → 그 결과를 jobId 키로
  in-memory dict 에 캐싱 → ``transcribe`` 호출자가 polling.
* 회화 라우터는 transcribe() 호출 → 결과 반환까지 동기적으로 await. polling
  체감 latency 는 broker 왕복 + GPU 추론 latency 와 거의 같음 (~1–2초).
* 실패 시 ``WhisperWorkerError`` raise → 호출자가 503 STT_UNAVAILABLE 로
  변환 (silent 빈 문자열 반환 금지 — 트랙 K 약속 보존).
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging
import time
import uuid
import wave
from typing import Any

from prometheus_client import REGISTRY, Counter, Histogram

from app.config.settings import settings
from app.kafka.producer import publish

logger = logging.getLogger(__name__)


_LATENCY_BUCKETS = (0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 13.0, 21.0)
_RTF_BUCKETS = (0.05, 0.1, 0.15, 0.25, 0.4, 0.6, 1.0, 1.5, 2.5, 4.0, 8.0)


def _safe_histogram(name: str, *args, **kwargs) -> Histogram:
    """모듈 reload (테스트) 시 prometheus 의 ``Duplicated timeseries`` 회피.

    같은 이름의 메트릭이 이미 있으면 그것을 재사용 (이름 keyed). 새 정의면
    그대로 생성. 프로덕션에선 모듈이 한 번만 로드되므로 분기 없는 단순
    생성과 동일하지만, 테스트가 ``importlib.reload`` 로 settings 를 새로
    바인딩할 때 메트릭이 두 번 등록되는 사고를 막는다.
    """
    existing = REGISTRY._names_to_collectors.get(name)
    if existing is not None:
        return existing  # type: ignore[return-value]
    return Histogram(name, *args, **kwargs)


def _safe_counter(name: str, *args, **kwargs) -> Counter:
    existing = REGISTRY._names_to_collectors.get(name)
    if existing is not None:
        return existing  # type: ignore[return-value]
    return Counter(name, *args, **kwargs)


_whisper_latency_seconds = _safe_histogram(
    "whisper_transcribe_latency_seconds",
    "Wall-clock latency of a Whisper transcribe call.",
    labelnames=("transport", "status"),
    buckets=_LATENCY_BUCKETS,
)
_whisper_audio_seconds = _safe_histogram(
    "whisper_audio_duration_seconds",
    "Duration of the input audio passed to Whisper, in seconds.",
    buckets=(0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 13.0, 21.0, 34.0),
)
_whisper_rtf = _safe_histogram(
    "whisper_realtime_factor",
    "Wall-clock latency divided by audio duration (lower is faster).",
    labelnames=("transport",),
    buckets=_RTF_BUCKETS,
)
_whisper_failures = _safe_counter(
    "whisper_transcribe_failures_total",
    "Worker-call failures by category (timeout/error/empty).",
    labelnames=("reason",),
)


class WhisperWorkerError(RuntimeError):
    """worker 호출 실패. ai-service 가 명확하게 사용자에게 에러를 반환.

    ``reason`` 으로 실패 카테고리를 들고 다닌다 — 호출자(라우터)가
    학습자에게 노출할 에러 코드/메시지를 정확히 분기할 수 있도록.
    값: ``"timeout"`` | ``"empty"`` | ``"worker_error"`` | ``"publish"``.
    """

    def __init__(self, message: str, reason: str = "unknown") -> None:
        super().__init__(message)
        self.reason = reason


# ---------------------------------------------------------------------------
# Kafka response cache — populated by ``consume_whisper_responses`` (in
# app.kafka.consumer), drained by ``transcribe`` waiting on a per-jobId event.
# ---------------------------------------------------------------------------


# jobId → response dict.
_pending_responses: dict[str, dict[str, Any]] = {}
# jobId → asyncio.Event signalling that the response has arrived.
_pending_events: dict[str, asyncio.Event] = {}


def _register_pending(job_id: str) -> asyncio.Event:
    """Register a pending whisper request — caller awaits the returned event."""
    event = asyncio.Event()
    _pending_events[job_id] = event
    return event


def _discard_pending(job_id: str) -> None:
    _pending_responses.pop(job_id, None)
    _pending_events.pop(job_id, None)


def deliver_response(job_id: str, payload: dict[str, Any]) -> None:
    """Called by the Kafka consumer for every ``whisper_response`` message.

    If nobody is waiting for this jobId (consumer restarted mid-flight, e.g.)
    the message is dropped — there's no consumer to hand it to.
    """
    event = _pending_events.get(job_id)
    if event is None:
        logger.info(
            "whisper_response for unknown jobId — dropping",
            extra={"jobId": job_id},
        )
        return
    _pending_responses[job_id] = payload
    event.set()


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


async def transcribe(audio_bytes: bytes) -> str:
    """회화 STT — Whisper worker 호출 (Kafka). 음성 → 인식된 한국어 텍스트.

    내부 흐름:
        1. jobId 발급 + ``_pending_events[jobId]`` 등록.
        2. ``whisper_request`` topic 으로 base64 inline audio publish.
        3. event 를 ``settings.whisper_worker_timeout_s`` 만큼 await.
        4. 응답 도착 시 ``_pending_responses[jobId]`` 에서 payload 회수.
        5. ``error`` 채워졌으면 ``WhisperWorkerError`` raise.

    실패 시 ``WhisperWorkerError`` 를 raise. 호출자는 이를 사용자 응답
    레벨의 명확한 에러로 변환 (silent 빈 문자열 반환 금지 — 트랙 K 약속).
    """
    transport = "kafka"
    audio_duration = _audio_duration_seconds(audio_bytes)
    started = time.perf_counter()
    job_id = str(uuid.uuid4())
    event = _register_pending(job_id)

    try:
        try:
            payload = {
                "jobId": job_id,
                "audio": base64.b64encode(audio_bytes).decode("utf-8"),
                "language": settings.whisper_language,
                "beamSize": settings.whisper_beam_size,
            }
            await publish(settings.kafka_topics.whisper_request, payload)
        except Exception as exc:
            _whisper_failures.labels(reason="publish").inc()
            elapsed = time.perf_counter() - started
            _whisper_latency_seconds.labels(
                transport=transport, status="error"
            ).observe(elapsed)
            raise WhisperWorkerError(
                f"failed to publish whisper_request: {exc}",
                reason="publish",
            ) from exc

        timeout = float(settings.whisper_worker_timeout_s)
        try:
            await asyncio.wait_for(event.wait(), timeout=timeout)
        except asyncio.TimeoutError as exc:
            _whisper_failures.labels(reason="timeout").inc()
            elapsed = time.perf_counter() - started
            _whisper_latency_seconds.labels(
                transport=transport, status="timeout"
            ).observe(elapsed)
            logger.warning(
                "whisper_transcribe_timeout",
                extra={
                    "jobId": job_id,
                    "transport": transport,
                    "audioBytes": len(audio_bytes),
                    "audioSeconds": audio_duration,
                    "timeoutSeconds": timeout,
                },
            )
            raise WhisperWorkerError(
                f"whisper worker timed out after {timeout}s",
                reason="timeout",
            ) from exc

        response = _pending_responses.get(job_id, {})
        if not response:
            _whisper_failures.labels(reason="empty").inc()
            elapsed = time.perf_counter() - started
            _whisper_latency_seconds.labels(
                transport=transport, status="error"
            ).observe(elapsed)
            raise WhisperWorkerError(
                "whisper worker returned empty response",
                reason="empty",
            )

        if response.get("error"):
            _whisper_failures.labels(reason="worker_error").inc()
            elapsed = time.perf_counter() - started
            _whisper_latency_seconds.labels(
                transport=transport, status="error"
            ).observe(elapsed)
            logger.warning(
                "whisper_worker_error",
                extra={
                    "jobId": job_id,
                    "error": response.get("error"),
                    "audioBytes": len(audio_bytes),
                    "audioSeconds": audio_duration,
                },
            )
            raise WhisperWorkerError(
                f"worker error: {response.get('error')}",
                reason="worker_error",
            )

        elapsed = time.perf_counter() - started
        text = (response.get("text") or "").strip()
        reported_duration = response.get("duration") or audio_duration

        _whisper_latency_seconds.labels(
            transport=transport, status="ok"
        ).observe(elapsed)
        if reported_duration and reported_duration > 0:
            _whisper_audio_seconds.observe(reported_duration)
            _whisper_rtf.labels(transport=transport).observe(
                elapsed / reported_duration
            )

        logger.info(
            "whisper_transcribe",
            extra={
                "jobId": job_id,
                "transport": transport,
                "model": response.get("model"),
                "language": response.get("language"),
                "audioBytes": len(audio_bytes),
                "audioSeconds": round(reported_duration, 4)
                if reported_duration is not None
                else None,
                "elapsedSeconds": round(elapsed, 4),
                "rtf": round(elapsed / reported_duration, 4)
                if reported_duration and reported_duration > 0
                else None,
                "chars": len(text),
            },
        )
        return text
    finally:
        _discard_pending(job_id)


# ---------------------------------------------------------------------------
# Lifecycle compat shims — main.py imports these. Track K 시절 부팅 검증
# (`_get_whisper_model` / `ping_worker`) 은 HTTP URL 의존이 핵심이었지만,
# Kafka 전환 후엔 broker 가능성 검증으로 의미 변경됨. broker 부재 시
# producer 가 첫 publish 에서 자연스럽게 실패하므로 추가 ping 은 불필요.
# 인터페이스는 유지 — 다른 모듈이 import 하므로 caller 변경을 줄임.
# ---------------------------------------------------------------------------


def _get_whisper_model() -> None:
    """Compat shim. Track Q 이후 모델은 worker 가 들고 있고 ai-service 는
    Kafka 클라이언트라 의미 없음. URL hard-fail 검증도 사라짐 — Kafka
    bootstrap 은 producer 가 첫 publish 에서 확인.
    """
    return None


async def ping_worker() -> bool:
    """Compat shim — 항상 True. Track K 의 HTTP health probe 는 사라졌고,
    Kafka broker 도달 여부는 첫 publish 에서 자연스럽게 드러나므로 부팅
    시점 별도 ping 은 불필요. main.py 가 여전히 호출하므로 인터페이스는
    유지.
    """
    return True
