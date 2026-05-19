"""whisper-worker entry point.

Track Q (2026-05-19): Kafka 기반 워커로 전환. speech-worker /
conversation-worker 와 동일 패턴 — FastAPI 는 healthcheck + metrics 의
probe 용으로만 유지하고, 실제 작업은 ``transports.kafka_worker`` 가
``whisper_request`` topic 을 consume → 모델 추론 → ``whisper_response``
publish.

Boot order:
    1. JSON 로깅 + FastAPI 인스턴스 빌드.
    2. lifespan: 모델 prefetch (실패 시 RuntimeError → Pod 재시작 트리거)
       와 Kafka consumer task 시작.
    3. uvicorn 이 0.0.0.0:HEALTH_PORT 에 bind (probe 만 — inference 요청
       경로 아님).
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.common.logging import configure_logging, get_logger
from app.config.settings import settings
from app.core import whisper_service
from app.transports.kafka_worker import run_kafka_worker

configure_logging(level=os.getenv("BAREUN_LOG_LEVEL", "INFO"), json=True)
logger = get_logger(__name__)


async def _warmup_model() -> None:
    """Warmup: 모델 prefetch — cold-start 비용을 첫 사용자 요청에 묻히지
    않도록. ``RUNPOD_SKIP_WARMUP=1`` 로 비활성 (테스트 / 빠른 부팅용)."""
    if os.environ.get("RUNPOD_SKIP_WARMUP") == "1":
        logger.info("whisper-worker.warmup_skipped (RUNPOD_SKIP_WARMUP=1)")
        return
    try:
        await whisper_service.get_model()
    except Exception as exc:
        # 모델 로드 실패는 fatal — RunPod 가 Pod 을 재시작해 복구 시도.
        logger.exception("whisper-worker.warmup_failed")
        raise RuntimeError("whisper model warmup failed") from exc


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info(
        "whisper-worker.starting",
        extra={
            "modelId": settings.whisper_model_id,
            "device": settings.whisper_device,
            "dtype": settings.whisper_dtype,
            "language": settings.whisper_language,
            "port": settings.server_port,
            "kafkaBootstrap": settings.kafka_bootstrap_servers,
            "kafkaRequestTopic": settings.kafka_whisper_request_topic,
            "kafkaResponseTopic": settings.kafka_whisper_response_topic,
        },
    )

    # Warmup model + start Kafka consumer in parallel so the first request
    # arrives into a hot pipeline. 주의: asyncio.gather(...) 는 _GatheringFuture
    # 를 반환하는데 create_task() 는 coroutine 만 받아 TypeError. wrapper
    # coroutine 으로 감싸야 함 (speech-worker hotfix 2026-05-19 와 동일).
    async def _warmup_all() -> None:
        await _warmup_model()

    warmup_task = asyncio.create_task(_warmup_all())
    consumer_task = asyncio.create_task(run_kafka_worker())
    try:
        yield
    finally:
        warmup_task.cancel()
        consumer_task.cancel()
        await asyncio.gather(warmup_task, consumer_task, return_exceptions=True)
        logger.info("whisper-worker.stopped")


app = FastAPI(title="whisper-worker", version="0.2.0", lifespan=lifespan)


@app.get("/actuator/health", tags=["health"])
async def health() -> dict[str, str]:
    """Liveness probe — RunPod / docker-compose용."""
    return {"status": "UP"}


@app.get("/actuator/live", tags=["health"])
async def liveness() -> dict[str, str]:
    """Liveness check — 컨테이너가 살아 있는지만 확인."""
    return {"status": "UP"}


@app.get("/actuator/ready", tags=["health"])
async def readiness() -> dict[str, str]:
    """모델 로드 완료 후 UP. 그 전엔 STARTING."""
    return {"status": "UP" if whisper_service.is_loaded() else "STARTING"}


@app.get("/metrics", tags=["observability"])
async def metrics() -> Response:
    """Prometheus scrape endpoint — whisper_worker_* 메트릭 노출."""
    data = generate_latest()
    return Response(content=data, media_type=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    try:
        uvicorn.run(
            "app.main:app",
            host="0.0.0.0",
            port=settings.server_port,
            log_level="info",
        )
    except KeyboardInterrupt:
        pass
