"""speech-worker entry point.

Boots the Kafka consumer behind a minimal FastAPI app — the FastAPI
side only exists so RunPod / docker-compose can probe
``/actuator/health`` without caring how requests reach the worker.
The actual work happens in ``transports.kafka_worker.run_kafka_worker``,
which subscribes to ``speech_request`` and publishes ``speech_response``.

We intentionally keep this single-transport. Earlier iterations tried
HTTP / RunPod-handler fallbacks for serverless modes; the final design
is RunPod **Pod** + Kafka, so anything else is dead complexity.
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
from app.transports.kafka_worker import run_kafka_worker

# Structured JSON logging per AI/docs/logging-contracts.md.
# Honor BAREUN_LOG_LEVEL for ad-hoc DEBUG runs without code changes.
configure_logging(level=os.getenv("BAREUN_LOG_LEVEL", "INFO"), json=True)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info(
        "speech-worker.starting",
        extra={
            "kafkaBootstrap": settings.kafka_bootstrap_servers,
            "checkpoint": settings.model_checkpoint_dir,
            "device": settings.model_device,
        },
    )
    task = asyncio.create_task(run_kafka_worker())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        logger.info("speech-worker.stopped")


app = FastAPI(title="speech-worker", version="0.1.0", lifespan=lifespan)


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
    """Readiness check — 모델 로드 완료 여부 확인."""
    from app.core.pipeline import _worker_model_loaded

    wav2vec_ready = _worker_model_loaded.labels(model="wav2vec")._value.get() == 1.0
    status = "UP" if wav2vec_ready else "STARTING"
    return {"status": status}


@app.get("/metrics", tags=["observability"])
async def metrics() -> Response:
    """Prometheus scrape endpoint — bareun_worker_* 메트릭 노출."""
    data = generate_latest()
    return Response(content=data, media_type=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    try:
        uvicorn.run(
            "app.main:app",
            host="0.0.0.0",
            port=settings.health_port,
            log_level="info",
        )
    except KeyboardInterrupt:
        pass
