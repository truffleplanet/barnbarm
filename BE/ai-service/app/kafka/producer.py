import asyncio
import json

from aiokafka import AIOKafkaProducer

from app.common.logging import current_context, get_logger
from app.config.settings import settings
from app.services.redis_service import set_job_result

logger = get_logger(__name__)

_producer: AIOKafkaProducer | None = None
_producer_lock = asyncio.Lock()


async def get_producer() -> AIOKafkaProducer:
    global _producer

    if _producer is not None:
        return _producer

    async with _producer_lock:
        if _producer is not None:
            return _producer

        producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=lambda v: json.dumps(v, ensure_ascii=False).encode("utf-8"),
        )
        await producer.start()
        logger.info(
            "kafka producer started",
            extra={"bootstrap": settings.kafka_bootstrap_servers},
        )
        _producer = producer
        return _producer


async def stop_producer() -> None:
    global _producer

    async with _producer_lock:
        if _producer is not None:
            await _producer.stop()
            _producer = None
            logger.info("kafka producer stopped")


async def publish(topic: str, message: dict) -> None:
    """Send ``message`` to ``topic``. Injects ``requestId`` into the
    payload from the current contextvar so downstream workers can pick
    it up and rebind for correlation across services.
    """
    producer = await get_producer()

    # Stamp the current request id onto the outbound payload, but only
    # when caller didn't already set one (don't clobber explicit values).
    ctx = current_context()
    if "requestId" in ctx and "requestId" not in message:
        message["requestId"] = ctx["requestId"]

    payload_bytes = json.dumps(message, ensure_ascii=False).encode("utf-8")
    await producer.send_and_wait(topic, message)

    job_id = message.get("jobId")
    logger.info(
        "kafka publish ok",
        extra={
            "topic": topic,
            "bytes": len(payload_bytes),
            "jobId": job_id,
            "hasRequestId": "requestId" in message,
        },
    )

    if job_id:
        await set_job_result(job_id, {"status": "PENDING"})
