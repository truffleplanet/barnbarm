"""Kafka transport — consumes speech_request, publishes speech_response.

Mirrors mock-ai-worker/app/workers/speech_worker.py 1:1 in structure;
``_generate_mock_response`` is replaced by a call to
``core.pipeline.process_speech_request``.

Concurrency: each incoming message spawns its own task so a slow
inference doesn't block other consumers. The recognizer singleton
serializes the heavy work internally (the loop's run_in_executor uses
the default ThreadPoolExecutor), which is enough for the early-launch
traffic profile. Move to a bounded ProcessPoolExecutor when GPU
saturates.
"""

from __future__ import annotations

import asyncio
import json
import logging

from aiokafka import AIOKafkaConsumer
from pydantic import ValidationError

from app.config.settings import settings
from app.core.models import SpeechRequest
from app.core.pipeline import process_speech_request
from app.kafka.producer import get_producer, publish, stop_producer

logger = logging.getLogger(__name__)


async def _handle_message(payload: dict) -> None:
    job_id = payload.get("jobId", "")
    try:
        req = SpeechRequest.model_validate(payload)
    except ValidationError as e:
        logger.warning("invalid speech_request jobId=%s: %s", job_id, e)
        return

    try:
        response = await process_speech_request(req)
    except Exception:
        logger.exception("pipeline failed jobId=%s", job_id)
        # Don't publish anything — ai-service will eventually expire the
        # PENDING entry. (We could publish an empty wordResults but that
        # would mark every word "correct", which is worse than silence.)
        return

    await publish(
        settings.kafka_speech_response_topic,
        response.model_dump(),
    )


async def run_kafka_worker() -> None:
    # Producer warms before consumer so the first published message
    # doesn't pay startup latency on top of inference latency.
    await get_producer()
    consumer = AIOKafkaConsumer(
        settings.kafka_speech_request_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=f"{settings.kafka_group_id}-speech",
        auto_offset_reset=settings.kafka_auto_offset_reset,
        enable_auto_commit=True,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )
    await consumer.start()
    pending: set[asyncio.Task] = set()
    logger.info(
        "speech-worker (kafka) consuming '%s' group='%s' bootstrap=%s",
        settings.kafka_speech_request_topic,
        f"{settings.kafka_group_id}-speech",
        settings.kafka_bootstrap_servers,
    )
    try:
        async for msg in consumer:
            job_id = msg.value.get("jobId")
            logger.info("Received speech_request: jobId=%s", job_id)
            task = asyncio.create_task(_handle_message(msg.value))
            pending.add(task)
            task.add_done_callback(pending.discard)
    finally:
        for task in list(pending):
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        await consumer.stop()
        await stop_producer()
        logger.info("speech-worker (kafka) stopped")
