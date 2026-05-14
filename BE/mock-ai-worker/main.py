import asyncio
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from app.config.settings import settings
from app.kafka.producer import get_producer, stop_producer
from app.workers.conversation_worker import run_conversation_worker
from app.workers.speech_worker import run_speech_worker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)

async def run_kafka_workers() -> None:
    # Workers are opt-out so a real worker (speech-worker / conversation-worker)
    # can take over one topic while the mock keeps serving the others. Defaults
    # remain True so existing dev setups don't change behavior silently.
    tasks: list = []
    if settings.mock_speech_enabled:
        tasks.append(run_speech_worker())
    else:
        logger.info("MOCK_SPEECH_ENABLED=false — skipping speech worker")
    if settings.mock_conversation_enabled:
        tasks.append(run_conversation_worker())
    else:
        logger.info("MOCK_CONVERSATION_ENABLED=false — skipping conversation worker")

    if not tasks:
        logger.warning("Both speech and conversation workers are disabled")
        return
    try:
        await asyncio.gather(*tasks)
    except asyncio.CancelledError:
        pass
    finally:
        await stop_producer()


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info(
        "Starting Mock AI Worker with Kafka '%s' (speech=%s, conversation=%s, delay=%.1fs)",
        settings.kafka_bootstrap_servers,
        settings.kafka_speech_request_topic,
        settings.kafka_conversation_request_topic,
        settings.mock_delay_seconds,
    )
    await get_producer()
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
