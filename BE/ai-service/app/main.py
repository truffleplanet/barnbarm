import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from prometheus_fastapi_instrumentator import Instrumentator

from app.config.settings import settings
from app.api.routes.router import api_router
from app.common.exception_handlers import register_exception_handlers
from app.kafka.consumer import consume_conversation_responses, consume_speech_responses
from app.kafka.producer import stop_producer
from app.services.whisper_service import _get_whisper_model


@asynccontextmanager
async def lifespan(_: FastAPI):
    if not settings.google_api_key:
        raise RuntimeError(
            "GOOGLE_API_KEY is not configured. Add it to BE/.env and restart the service."
        )
    await asyncio.to_thread(_get_whisper_model)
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
