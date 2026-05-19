"""whisper-worker entry point.

speech-worker / conversation-worker 와 달리 이 워커는 Kafka 가 아니라
**FastAPI HTTP + WebSocket** 으로 ai-service 와 직접 통신. 모델 로드는
앱 시작 시 lifespan 에서 한 번 (warmup) — 첫 사용자 요청 latency 에
모델 로드(수십 초) 가 묻혀 보이지 않도록.

Boot order:
    1. JSON 로깅 + FastAPI 인스턴스 빌드.
    2. lifespan: 모델 prefetch (실패 시 RuntimeError → Pod 재시작 트리거).
    3. uvicorn 이 0.0.0.0:HEALTH_PORT 에 bind.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.api.routes.transcribe import router as transcribe_router
from app.common.logging import configure_logging, get_logger
from app.config.settings import settings
from app.core import whisper_service

configure_logging(level=os.getenv("BAREUN_LOG_LEVEL", "INFO"), json=True)
logger = get_logger(__name__)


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
        },
    )
    # Warmup: 모델 prefetch. cold-start 비용을 첫 사용자 요청에 묻히지
    # 않도록. RUNPOD_SKIP_WARMUP=1 로 비활성 (테스트 / 빠른 부팅용).
    if os.environ.get("RUNPOD_SKIP_WARMUP") != "1":
        try:
            await whisper_service.get_model()
        except Exception:
            logger.exception("whisper-worker.warmup_failed")
            raise
    yield
    logger.info("whisper-worker.stopped")


app = FastAPI(title="whisper-worker", version="0.1.0", lifespan=lifespan)
app.include_router(transcribe_router)


@app.get("/actuator/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "UP"}


@app.get("/actuator/live", tags=["health"])
async def liveness() -> dict[str, str]:
    return {"status": "UP"}


@app.get("/actuator/ready", tags=["health"])
async def readiness() -> dict[str, str]:
    """모델 로드 완료 후 UP. 그 전엔 STARTING."""
    return {"status": "UP" if whisper_service.is_loaded() else "STARTING"}


@app.get("/metrics", tags=["observability"])
async def metrics() -> Response:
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
