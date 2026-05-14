"""conversation-worker entry point.

Mirrors ``BE/speech-worker/app/main.py``. Boots a Kafka consumer behind a
minimal FastAPI app for orchestrator probes. The extra wrinkle vs.
speech-worker: this Pod also hosts a ``llama-server`` subprocess that must
become ready before Kafka starts pulling messages, otherwise the very
first conversation_request would race the model loader.

Boot order:
    1. Fork ``llama-server`` (sync) — fast, returns once the process is
       alive.
    2. Poll ``/health`` until the model is loaded (async).
    3. Spawn ``run_kafka_worker`` task. Health endpoint flips to UP.

Shutdown reverses: cancel consumer task → stop producer → SIGTERM
llama-server.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Response

from app.config.settings import settings
from app.core import llama_server
from app.transports.kafka_worker import run_kafka_worker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info(
        "Starting conversation-worker kafka=%s gemma=%s llama=%s:%s",
        settings.kafka_bootstrap_servers,
        settings.gemma_model_path,
        settings.llama_server_host,
        settings.llama_server_port,
    )
    llama_server.start()
    try:
        await llama_server.wait_until_ready()
    except Exception:
        llama_server.stop()
        raise

    task = asyncio.create_task(run_kafka_worker())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        llama_server.stop()
        logger.info("conversation-worker stopped")


app = FastAPI(title="conversation-worker", version="0.1.0", lifespan=lifespan)


@app.get("/actuator/health")
async def health() -> Response:
    # Only report UP when llama-server is still alive. If it died after
    # boot the Pod should be considered unhealthy so the orchestrator
    # restarts it rather than silently dropping conversation traffic.
    if llama_server.is_alive():
        return Response(content='{"status":"UP"}', media_type="application/json")
    return Response(
        content='{"status":"DOWN","reason":"llama-server not running"}',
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
