"""Module-level AIOKafkaProducer singleton.

Mirrors mock-ai-worker's producer so this drop-in replacement uses the
same connection / serializer settings. JSON is encoded with
``ensure_ascii=False`` so Korean feedback strings stay legible on the
wire — BE/ai-service decodes with utf-8 unconditionally.
"""

from __future__ import annotations

import json
import logging

from aiokafka import AIOKafkaProducer

from app.config.settings import settings

logger = logging.getLogger(__name__)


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
        logger.info("Kafka producer started → %s", settings.kafka_bootstrap_servers)
    return _producer


async def stop_producer() -> None:
    global _producer
    if _producer is not None:
        await _producer.stop()
        _producer = None
        logger.info("Kafka producer stopped")


async def publish(topic: str, message: dict) -> None:
    producer = await get_producer()
    await producer.send_and_wait(topic, message)
    logger.info("Published to %s: jobId=%s", topic, message.get("jobId"))
