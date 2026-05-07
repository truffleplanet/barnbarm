import asyncio
import json

from aiokafka import AIOKafkaProducer

from app.config.settings import settings
from app.services.redis_service import set_job_result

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
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        )
        await producer.start()

        _producer = producer
        return _producer


async def stop_producer() -> None:
    global _producer

    async with _producer_lock:
        if _producer is not None:
            await _producer.stop()
            _producer = None


async def publish(topic: str, message: dict) -> None:
    producer = await get_producer()

    await producer.send_and_wait(topic, message)

    if job_id := message.get("jobId"):
        await set_job_result(job_id, {"status": "PENDING"})