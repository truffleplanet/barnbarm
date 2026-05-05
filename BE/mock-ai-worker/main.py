import asyncio
import logging

import uvicorn
from fastapi import FastAPI

from app.kafka.producer import stop_producer
from app.workers.llm_worker import run_llm_worker
from app.workers.speech_worker import run_speech_worker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Mock AI Worker", version="0.1.0")


@app.get("/actuator/health")
async def health():
    return {"status": "UP"}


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


async def main() -> None:
    logger.info("Starting Mock AI Worker")

    kafka_task = asyncio.create_task(run_kafka_workers())

    config = uvicorn.Config(app, host="0.0.0.0", port=8001, log_level="warning")
    server = uvicorn.Server(config)

    try:
        await server.serve()
    finally:
        kafka_task.cancel()
        await asyncio.gather(kafka_task, return_exceptions=True)
        logger.info("Mock AI Worker stopped")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
