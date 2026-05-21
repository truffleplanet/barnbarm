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
from app.kafka.consumer import (
    consume_conversation_responses,
    consume_speech_responses,
    consume_whisper_responses,
)
from app.kafka.producer import stop_producer

# Configure structured logging once at import time so even modules that
# emit during boot (lifespan startup) follow the JSON contract. The
# helper itself is idempotent — multiple calls just replace handlers.
configure_logging(level=os.getenv("BAREUN_LOG_LEVEL", "INFO"), json=True)

logger = get_logger(__name__)


# X-Request-Id format: alphanumeric + dash/underscore, up to 64 chars.
# See AI/docs/contracts/logging-contracts.md §1.1.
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
    if not settings.gcp_project_id or not settings.gcp_sa_key_b64:
        raise RuntimeError(
            "GCP credentials missing. Set GCP_PROJECT_ID and GCP_SA_KEY_B64 "
            "(base64 of the service account JSON) in the ai-service .env."
        )
    # Track Q (2026-05-19): Whisper STT 는 BE/whisper-worker (RunPod GPU Pod)
    # 가 Kafka 로 처리. ai-service 는 더 이상 worker URL 을 쓰지 않으므로
    # 부팅 시점 ping 검증이 사라짐 — broker 도달 실패는 첫 publish 에서
    # 자연스럽게 surface 됨 (speech / conversation 패턴과 동일).
    speech_consumer_task = asyncio.create_task(consume_speech_responses())
    conversation_consumer_task = asyncio.create_task(consume_conversation_responses())
    whisper_consumer_task = asyncio.create_task(consume_whisper_responses())
    try:
        yield
    finally:
        speech_consumer_task.cancel()
        conversation_consumer_task.cancel()
        whisper_consumer_task.cancel()
        await stop_producer()
        for task in (
            speech_consumer_task,
            conversation_consumer_task,
            whisper_consumer_task,
        ):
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
