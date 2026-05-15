"""Module-level AIOKafkaProducer singleton.

Mirrors mock-ai-worker's producer so this drop-in replacement uses the
same connection / serializer settings. JSON is encoded with
``ensure_ascii=False`` so Korean feedback strings stay legible on the
wire — BE/ai-service decodes with utf-8 unconditionally.

LS3: ``publish`` injects ``requestId`` from the current contextvar
into the outbound payload (LS3 contract §1.3 + Kafka section). The
caller can still pass an explicit ``requestId`` and it won't be
clobbered.
"""

from __future__ import annotations

import json

from aiokafka import AIOKafkaProducer

from app.common.logging import current_context, get_logger
from app.config.settings import settings

logger = get_logger(__name__)


_producer: AIOKafkaProducer | None = None


async def get_producer() -> AIOKafkaProducer:
    global _producer
    if _producer is None:
        _producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            value_serializer=lambda v: json.dumps(v, ensure_ascii=False).encode(
                "utf-8"
            ),
        )
        await _producer.start()
        logger.info(
            "kafka producer started",
            extra={"bootstrap": settings.kafka_bootstrap_servers},
        )
    return _producer


async def stop_producer() -> None:
    global _producer
    if _producer is not None:
        await _producer.stop()
        _producer = None
        logger.info("kafka producer stopped")


async def publish(topic: str, message: dict) -> None:
    producer = await get_producer()

    # Stamp the contextvar requestId onto the outbound payload, but only
    # when caller didn't already set one. See LS3 + contracts §1.3.
    ctx = current_context()
    if "requestId" in ctx and "requestId" not in message:
        message["requestId"] = ctx["requestId"]

    payload_bytes = json.dumps(message, ensure_ascii=False).encode("utf-8")
    await producer.send_and_wait(topic, message)
    logger.info(
        "kafka publish ok",
        extra={
            "topic": topic,
            "bytes": len(payload_bytes),
            "jobId": message.get("jobId"),
            "hasRequestId": "requestId" in message,
        },
    )
