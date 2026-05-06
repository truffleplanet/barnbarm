import asyncio
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.config.settings import settings
from app.kafka.producer import stop_producer
from app.workers.llm_worker import run_llm_worker
from app.workers.speech_worker import run_speech_worker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)

async def run_kafka_workers() -> None:
    try:
        await asyncio.gather(
            run_speech_worker(),
            run_llm_worker(),
        )
    except asyncio.CancelledError:
        pass
    finally:
        await stop_producer()


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info(
        "Starting Mock AI Worker with Kafka '%s' (speech=%s, llm=%s)",
        settings.kafka_bootstrap_servers,
        settings.kafka_speech_request_topic,
        settings.kafka_llm_request_topic,
    )
    kafka_task = asyncio.create_task(run_kafka_workers())
    try:
        yield
    finally:
        kafka_task.cancel()
        await asyncio.gather(kafka_task, return_exceptions=True)
        logger.info("Mock AI Worker stopped")


app = FastAPI(title="Mock AI Worker", version="0.1.0", lifespan=lifespan)


@app.get("/actuator/health")
async def health():
    return {"status": "UP"}


if __name__ == "__main__":
    try:
        uvicorn.run(app, host="0.0.0.0", port=8001, log_level="warning")
    except KeyboardInterrupt:
        pass
