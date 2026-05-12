"""ai-worker entry point.

Selects a transport at startup based on ``AI_WORKER_TRANSPORT`` and hands
the long-running task to it. Every transport calls into the *same*
``core.pipeline.process_speech_request`` so the inference path stays
identical across Kafka / HTTP / RunPod handler deployments.

A minimal FastAPI app is always mounted for ``/actuator/health`` so
container orchestrators and the dev compose can probe liveness without
caring which transport is active.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.config.settings import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def _run_transport() -> None:
    """Resolve and run the configured transport. Each transport is its
    own long-running coroutine that owns its consumer/server lifecycle.
    """
    if settings.transport == "kafka":
        from app.transports.kafka_worker import run_kafka_worker

        await run_kafka_worker()
    elif settings.transport == "http":
        from app.transports.http_handler import run_http_handler

        await run_http_handler()
    else:  # pragma: no cover — pydantic Literal blocks other values
        raise ValueError(f"unknown transport: {settings.transport}")


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info(
        "Starting ai-worker transport=%s kafka=%s checkpoint=%s device=%s",
        settings.transport,
        settings.kafka_bootstrap_servers,
        settings.model_checkpoint_dir,
        settings.model_device,
    )
    task = asyncio.create_task(_run_transport())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        logger.info("ai-worker stopped")


app = FastAPI(title="ai-worker", version="0.1.0", lifespan=lifespan)


@app.get("/actuator/health")
async def health() -> dict[str, str]:
    return {"status": "UP"}


if __name__ == "__main__":
    try:
        uvicorn.run(
            "app.main:app",
            host="0.0.0.0",
            port=settings.http_port,
            log_level="info",
        )
    except KeyboardInterrupt:
        pass
