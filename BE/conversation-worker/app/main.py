"""conversation-worker entry point.

Mirrors ``BE/speech-worker/app/main.py``. Boots a Kafka consumer behind a
minimal FastAPI app for orchestrator probes. The extra wrinkle vs.
speech-worker: this Pod also hosts a ``vllm`` subprocess that must become
ready before Kafka starts pulling messages, otherwise the very first
conversation_request would race the model loader.

Boot order:
    1. Fork ``vllm serve`` (sync) — returns once the process is alive.
    2. Poll ``/health`` until the model is loaded (async).
    3. Spawn ``run_kafka_worker`` task. Health endpoint flips to UP.

Shutdown reverses: cancel consumer task → stop producer → SIGTERM vllm.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Response

from app.common.logging import configure_logging, get_logger
from app.config.settings import settings
from app.core import vllm_server
from app.transports.kafka_worker import run_kafka_worker

# Structured JSON logging per AI/docs/contracts/logging-contracts.md.
configure_logging(level=os.getenv("BAREUN_LOG_LEVEL", "INFO"), json=True)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info(
        "conversation-worker.starting",
        extra={
            "kafkaBootstrap": settings.kafka_bootstrap_servers,
            "gemmaModelDir": settings.gemma_model_dir,
            "vllmHost": settings.vllm_server_host,
            "vllmPort": settings.vllm_server_port,
        },
    )
    vllm_server.start()
    try:
        await vllm_server.wait_until_ready()
    except Exception:
        vllm_server.stop()
        raise

    task = asyncio.create_task(run_kafka_worker())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        vllm_server.stop()
        logger.info("conversation-worker.stopped")


app = FastAPI(title="conversation-worker", version="0.1.0", lifespan=lifespan)


@app.get("/actuator/health")
async def health() -> Response:
    # Only report UP when vllm is still alive. If it died after boot the
    # Pod should be considered unhealthy so the orchestrator restarts it
    # rather than silently dropping conversation traffic.
    if vllm_server.is_alive():
        return Response(content='{"status":"UP"}', media_type="application/json")
    return Response(
        content='{"status":"DOWN","reason":"vllm not running"}',
        media_type="application/json",
        status_code=503,
    )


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
