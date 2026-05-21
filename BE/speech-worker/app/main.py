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

# Structured JSON logging per AI/docs/contracts/logging-contracts.md.
# Honor BAREUN_LOG_LEVEL for ad-hoc DEBUG runs without code changes.
configure_logging(level=os.getenv("BAREUN_LOG_LEVEL", "INFO"), json=True)
logger = get_logger(__name__)


async def _warmup_g2p() -> None:
    """Run a dummy G2P pass to pay the g2pk2 + mecab + table init cost
    at startup instead of on the first user request.

    g2pk2 lazy-loads mecab dictionaries + builds its 표준발음법 table on
    first call, which takes ~600–800 ms cold. Warming here moves that
    onto the worker's startup latency budget where it's invisible to
    end users. Failure is logged but never fatal — first request will
    just pay the cost itself.
    """
    try:
        loop = asyncio.get_running_loop()

        def _do_warmup() -> tuple[float, float]:
            import time as _time

            from bareun_g2p import hangul_to_ksampa, to_g2p_result_cached

            t0 = _time.perf_counter()
            out = to_g2p_result_cached("바른발음 워밍업")
            t1 = _time.perf_counter()
            # Also touch hangul_to_ksampa so its tables are imported.
            hangul_to_ksampa(out.pronunciation)
            t2 = _time.perf_counter()
            return ((t1 - t0) * 1000.0, (t2 - t1) * 1000.0)

        g2p_ms, ksampa_ms = await loop.run_in_executor(None, _do_warmup)
        logger.info(
            "g2p warmup complete",
            extra={"g2pColdMs": round(g2p_ms), "ksampaMs": round(ksampa_ms)},
        )
    except Exception as exc:
        logger.warning(
            "g2p warmup failed — non-fatal", extra={"error": repr(exc)}
        )


async def _warmup_recognizer_at_startup() -> None:
    """Trigger the recognizer singleton load + warm forward at startup.

    ``get_recognizer`` is otherwise called lazily from the first Kafka
    message — that first message would pay ~1.4 s of weight load on top
    of the inference cost. Calling it here in the lifespan moves both
    weight load and warm forward off the user-visible latency budget.
    Failure is non-fatal: the lazy path still works and the next real
    request just absorbs the cold-start cost.
    """
    try:
        from app.core.recognizer import get_recognizer

        await get_recognizer()
    except Exception as exc:
        logger.warning(
            "recognizer startup warmup failed — non-fatal",
            extra={"error": repr(exc)},
        )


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
    # Warm G2P + recognizer in parallel with the Kafka consumer boot so
    # the first real message arrives into a hot pipeline.
    #
    # 주의: asyncio.gather(...) 는 `_GatheringFuture` 를 반환하는데,
    # asyncio.create_task() 는 coroutine 만 받는다. 직접 넘기면
    # `TypeError: a coroutine was expected, got <_GatheringFuture>` 로
    # lifespan 자체가 죽어 워커 부팅이 실패한다. wrapper coroutine 으로 감쌈.
    async def _warmup_all() -> None:
        await asyncio.gather(
            _warmup_g2p(),
            _warmup_recognizer_at_startup(),
            return_exceptions=True,
        )

    warmup_task = asyncio.create_task(_warmup_all())
    task = asyncio.create_task(run_kafka_worker())
    try:
        yield
    finally:
        warmup_task.cancel()
        task.cancel()
        await asyncio.gather(warmup_task, task, return_exceptions=True)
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
