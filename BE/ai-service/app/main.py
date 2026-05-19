import asyncio
import os
import re
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from prometheus_fastapi_instrumentator import Instrumentator
from starlette.middleware.base import BaseHTTPMiddleware

from app.common.logging import (
    bind_request_id,
    clear_request_id,
    configure_logging,
    get_logger,
)
from app.config.settings import settings
from app.api.routes.router import api_router
from app.common.exception_handlers import register_exception_handlers
from app.kafka.consumer import consume_conversation_responses, consume_speech_responses
from app.kafka.producer import stop_producer
from app.services.whisper_service import _get_whisper_model, ping_worker

# Configure structured logging once at import time so even modules that
# emit during boot (lifespan startup) follow the JSON contract. The
# helper itself is idempotent — multiple calls just replace handlers.
configure_logging(level=os.getenv("BAREUN_LOG_LEVEL", "INFO"), json=True)

logger = get_logger(__name__)


# X-Request-Id format: alphanumeric + dash/underscore, up to 64 chars.
# See AI/docs/logging-contracts.md §1.1.
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


def _coerce_request_id(raw: str | None) -> tuple[str, bool]:
    """Return (request_id, regenerated). ``regenerated`` is True when the
    incoming value was malformed or absent and we minted a fresh UUID.
    """
    if raw is None or not _REQUEST_ID_PATTERN.match(raw):
        return str(uuid.uuid4()), True
    return raw, False


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Bind a request-scoped ``X-Request-Id`` into contextvars.

    - Reads the header from the request; mints a UUIDv4 if absent or
      malformed (logged as WARN with the received value preserved).
    - Echoes the canonical value on the response so callers can
      correlate. Downstream Kafka publishers pick it up from the same
      contextvar, no parameter threading required.
    """

    async def dispatch(self, request, call_next):
        raw = request.headers.get("X-Request-Id")
        rid, regenerated = _coerce_request_id(raw)
        if regenerated and raw is not None:
            logger.warning(
                "received malformed X-Request-Id, regenerated",
                extra={"received": raw, "requestId": rid},
            )
        token = bind_request_id(rid)
        try:
            response = await call_next(request)
        finally:
            clear_request_id(token)
        response.headers["X-Request-Id"] = rid
        return response


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not settings.google_api_key:
        raise RuntimeError(
            "GOOGLE_API_KEY is not configured. Add it to BE/.env and restart the service."
        )
    # Track K: Whisper STT 는 BE/whisper-worker (RunPod GPU Pod) 가 처리.
    # ai-service 는 단순 HTTP 클라이언트라 in-process warmup 불필요.
    # 대신 worker URL 이 환경에 박혀 있고 도달 가능한지 부팅 시점에 검증.
    await asyncio.to_thread(_get_whisper_model)
    if not await ping_worker():
        logger.warning(
            "whisper-worker ping failed at startup — STT requests will surface "
            "errors until the worker is reachable",
            extra={"whisperWorkerUrl": settings.whisper_worker_url},
        )
    speech_consumer_task = asyncio.create_task(consume_speech_responses())
    conversation_consumer_task = asyncio.create_task(consume_conversation_responses())
    try:
        yield
    finally:
        speech_consumer_task.cancel()
        conversation_consumer_task.cancel()
        await stop_producer()
        for task in (speech_consumer_task, conversation_consumer_task):
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    lifespan=lifespan,
    title=settings.app_name,
    description=settings.app_description,
    version=settings.app_version,
    debug=settings.debug,
    swagger_ui_parameters={"persistAuthorization": True},
    openapi_tags=[],
)

# Middleware order: RequestIdMiddleware MUST run first so every other
# layer (instrumentator metrics, exception handlers) sees a bound id.
app.add_middleware(RequestIdMiddleware)


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )
    schema["components"]["securitySchemes"] = {
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
        }
    }
    for path in schema.get("paths", {}).values():
        for operation in path.values():
            operation["security"] = [{"BearerAuth": []}]
    app.openapi_schema = schema
    return schema


app.openapi = custom_openapi

app.include_router(router=api_router, prefix=settings.api_v1_prefix)

Instrumentator().instrument(app).expose(app, endpoint="/actuator/prometheus", include_in_schema=False)

register_exception_handlers(app)


@app.get("/actuator/health")
def health():
    return {"status": "UP"}
