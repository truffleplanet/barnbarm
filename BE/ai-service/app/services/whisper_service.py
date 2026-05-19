"""Whisper STT 호출 — RunPod GPU Pod (whisper-worker) HTTP/WS 클라이언트.

Track K (2026-05-19): 이전엔 faster-whisper 를 ai-service 안에서 로드해
EC2 main_api CPU 로 돌렸음. 그 모델 무게가 ai-service 전체를 GPU Pod 로
강제하거나 추론 latency 를 망쳤기 때문에, STT 만 별도 Pod
(``BE/whisper-worker``) 으로 분리.

운영 원칙:

* ``WHISPER_WORKER_URL`` 미설정 시 모듈 import 가 RuntimeError 로 hard fail.
  silent local fallback 은 금지 — 잘못된 라우팅이 production 에서 조용히
  RTF 10배 차이로 굳어지는 사고를 차단 (트랙 J1 약속).
* HTTP path 가 기본. WebSocket 은 추후 streaming 활성화 시 활성. 두 path
  는 같은 ``transcribe()`` interface 를 만족.
* ``httpx.AsyncClient`` 단일 인스턴스 + 재시도 2 회 (잠깐의 5xx / 네트워크
  깜빡임 흡수). 영구 장애에선 빠르게 포기 → 호출자가 PENDING 으로 만들어
  사용자에 명확한 에러.
"""

from __future__ import annotations

import asyncio
import io
import logging
import time
import wave
from functools import lru_cache
from urllib.parse import urlparse, urlunparse

import httpx
from prometheus_client import REGISTRY, Counter, Histogram

from app.config.settings import settings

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
    "Worker-call failures by category (network/http/decode/empty).",
    labelnames=("reason",),
)


class WhisperWorkerError(RuntimeError):
    """worker 호출 실패. ai-service 가 명확하게 사용자에게 에러를 반환."""


def _require_worker_url() -> str:
    url = settings.whisper_worker_url
    if not url:
        raise RuntimeError(
            "WHISPER_WORKER_URL is not configured. Whisper STT runs in the "
            "BE/whisper-worker RunPod Pod (Track K). Set the env var to the "
            "RunPod proxy URL (e.g. https://<pod-id>-8004.proxy.runpod.net). "
            "Refusing to silently fall back to in-process inference."
        )
    return url.rstrip("/")


@lru_cache(maxsize=1)
def _http_client() -> httpx.AsyncClient:
    base = _require_worker_url()
    # follow_redirects 는 RunPod proxy 가 location 헤더를 주는 경우 (드물지만)
    # 잡아내기 위함.
    return httpx.AsyncClient(
        base_url=base,
        timeout=httpx.Timeout(settings.whisper_worker_timeout_s),
        follow_redirects=True,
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


def _post_transcribe_url() -> str:
    return "/v1/transcribe"


def _ws_transcribe_url() -> str:
    """HTTP URL 의 scheme 만 wss/ws 로 바꿔 WS endpoint 도출."""
    explicit = settings.whisper_worker_ws_url
    if explicit:
        return explicit.rstrip("/") + "/v1/transcribe-ws"
    http = _require_worker_url()
    parsed = urlparse(http)
    scheme = "wss" if parsed.scheme == "https" else "ws"
    rebuilt = urlunparse((scheme, parsed.netloc, parsed.path, "", "", ""))
    return rebuilt.rstrip("/") + "/v1/transcribe-ws"


async def _post_transcribe(
    audio_bytes: bytes, *, language: str, beam_size: int
) -> dict:
    """단일 호출 + 재시도. 마지막 시도 실패 시 WhisperWorkerError."""
    client = _http_client()
    last_exc: Exception | None = None
    attempts = max(1, int(settings.whisper_worker_retries) + 1)
    for attempt in range(1, attempts + 1):
        try:
            files = {
                "audio": ("audio.wav", audio_bytes, "audio/wav"),
            }
            data = {
                "language": language,
                "beam_size": str(beam_size),
            }
            resp = await client.post(
                _post_transcribe_url(),
                files=files,
                data=data,
            )
            if resp.status_code >= 500:
                # transient — 재시도.
                last_exc = WhisperWorkerError(
                    f"worker HTTP {resp.status_code}: {resp.text[:200]}"
                )
                _whisper_failures.labels(reason=f"http_{resp.status_code}").inc()
                if attempt < attempts:
                    await asyncio.sleep(0.3 * attempt)
                    continue
                raise last_exc
            if resp.status_code >= 400:
                # 4xx 는 클라이언트 에러 — 재시도해도 의미 없음.
                _whisper_failures.labels(reason=f"http_{resp.status_code}").inc()
                raise WhisperWorkerError(
                    f"worker HTTP {resp.status_code}: {resp.text[:200]}"
                )
            return resp.json()
        except (httpx.TimeoutException, httpx.NetworkError) as e:
            last_exc = e
            _whisper_failures.labels(reason="network").inc()
            if attempt < attempts:
                await asyncio.sleep(0.3 * attempt)
                continue
            raise WhisperWorkerError(f"network error: {e}") from e

    # 도달 불가 — defensive
    raise WhisperWorkerError(f"unreachable: {last_exc!r}")


async def transcribe(audio_bytes: bytes) -> str:
    """회화 STT — Whisper worker 호출. 음성 → 인식된 한국어 텍스트.

    실패 시 ``WhisperWorkerError`` 를 raise. 호출자는 이를 사용자 응답
    레벨의 명확한 에러로 변환 (silent 빈 문자열 반환 금지).
    """
    transport = "http"
    audio_duration = _audio_duration_seconds(audio_bytes)
    started = time.perf_counter()

    try:
        payload = await _post_transcribe(
            audio_bytes,
            language=settings.whisper_language,
            beam_size=settings.whisper_beam_size,
        )
    except WhisperWorkerError:
        elapsed = time.perf_counter() - started
        _whisper_latency_seconds.labels(
            transport=transport, status="error"
        ).observe(elapsed)
        logger.exception(
            "whisper_transcribe_failed",
            extra={
                "transport": transport,
                "audioBytes": len(audio_bytes),
                "audioSeconds": audio_duration,
                "elapsedSeconds": round(elapsed, 4),
            },
        )
        raise

    elapsed = time.perf_counter() - started
    text = (payload.get("text") or "").strip()
    reported_duration = payload.get("duration") or audio_duration

    _whisper_latency_seconds.labels(
        transport=transport, status="ok"
    ).observe(elapsed)
    if reported_duration and reported_duration > 0:
        _whisper_audio_seconds.observe(reported_duration)
        _whisper_rtf.labels(transport=transport).observe(elapsed / reported_duration)

    logger.info(
        "whisper_transcribe",
        extra={
            "transport": transport,
            "model": payload.get("model"),
            "language": payload.get("language"),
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


async def ping_worker() -> bool:
    """``/actuator/health`` ping — boot-time 라우팅 검증용. 실패 시 False."""
    try:
        client = _http_client()
        resp = await client.get("/actuator/health")
        return resp.status_code == 200
    except Exception:
        logger.exception("whisper_worker_ping_failed")
        return False


# Compat shim: 기존 코드/테스트가 `_get_whisper_model` 을 import 해 warmup 호출.
# 이제 모델은 worker 가 들고 있고 ai-service 는 단순 HTTP 클라이언트라 warmup
# 동작이 의미 없음. 호환 위해 noop 함수 유지 + 부팅 시 worker URL 검증 호출.
def _get_whisper_model() -> None:
    _require_worker_url()
