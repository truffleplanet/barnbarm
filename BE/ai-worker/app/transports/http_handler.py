"""HTTP transport (placeholder for future Serverless / Pod-HTTP deployment).

Activated by ``AI_WORKER_TRANSPORT=http``. Exposes ``POST /infer`` with
the same :class:`SpeechRequest` body and ``SpeechResponse`` return shape
the Kafka transport uses, so swapping transports is a pure ops decision.

Kept minimal on purpose — when we actually wire RunPod Serverless or a
direct-HTTP Pod, the handler grows auth / rate-limit / RunPod adapter
glue. For now it's a runnable skeleton so the toggle and tests can
exercise it.
"""

from __future__ import annotations

import logging

import uvicorn
from fastapi import FastAPI

from app.config.settings import settings
from app.core.models import SpeechRequest, SpeechResponse
from app.core.pipeline import process_speech_request

logger = logging.getLogger(__name__)


http_app = FastAPI(title="ai-worker (http)", version="0.1.0")


@http_app.get("/actuator/health")
async def health() -> dict[str, str]:
    return {"status": "UP"}


@http_app.post("/infer", response_model=SpeechResponse)
async def infer(req: SpeechRequest) -> SpeechResponse:
    return await process_speech_request(req)


async def run_http_handler() -> None:
    logger.info(
        "ai-worker (http) starting on %s:%d",
        settings.http_host,
        settings.http_port,
    )
    config = uvicorn.Config(
        http_app,
        host=settings.http_host,
        port=settings.http_port,
        log_level="info",
    )
    server = uvicorn.Server(config)
    await server.serve()
