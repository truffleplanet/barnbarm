"""Kafka transport — consumes conversation_request, publishes conversation_response.

Direct sibling of ``BE/speech-worker/app/transports/kafka_worker.py``. Each
incoming message spawns its own task so a slow tutor call doesn't block
new consumes; the inner GemmaTutorClient call is itself thread-offloaded
inside ``pipeline.process_conversation_request``.

On any exception we **don't publish anything** — same policy as
speech-worker. ai-service expires the PENDING entry after 60s
(``_JOB_PENDING_TTL`` in ``conversation_service.py``), so the user gets
a clean ERROR rather than a half-baked response.
"""

from __future__ import annotations

import asyncio
import json
import logging

from aiokafka import AIOKafkaConsumer
from pydantic import ValidationError

from app.config.settings import settings
from app.core.models import ConversationRequest
from app.core.pipeline import TutorParseError, process_conversation_request
from app.kafka.producer import get_producer, publish, stop_producer

logger = logging.getLogger(__name__)


async def _handle_message(payload: dict) -> None:
    job_id = payload.get("jobId", "")
    try:
        req = ConversationRequest.model_validate(payload)
    except ValidationError as e:
        logger.warning("invalid conversation_request jobId=%s: %s", job_id, e)
        return

    try:
        response = await process_conversation_request(req)
    except TutorParseError:
        logger.exception("tutor JSON parse failed jobId=%s", job_id)
        return
    except Exception:
        logger.exception("pipeline failed jobId=%s", job_id)
        return

    await publish(
        settings.kafka_conversation_response_topic,
        response.model_dump(),
    )


async def run_kafka_worker() -> None:
    # Producer warms before consumer so the first published message
    # doesn't pay startup latency on top of inference latency.
    await get_producer()
    consumer = AIOKafkaConsumer(
        settings.kafka_conversation_request_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=f"{settings.kafka_group_id}-conversation",
        auto_offset_reset=settings.kafka_auto_offset_reset,
        enable_auto_commit=True,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )
    await consumer.start()
    pending: set[asyncio.Task] = set()
    logger.info(
        "conversation-worker (kafka) consuming '%s' group='%s' bootstrap=%s",
        settings.kafka_conversation_request_topic,
        f"{settings.kafka_group_id}-conversation",
        settings.kafka_bootstrap_servers,
    )
    try:
        async for msg in consumer:
            job_id = msg.value.get("jobId")
            logger.info("Received conversation_request: jobId=%s", job_id)
            task = asyncio.create_task(_handle_message(msg.value))
            pending.add(task)
            task.add_done_callback(pending.discard)
    finally:
        for task in list(pending):
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        await consumer.stop()
        await stop_producer()
        logger.info("conversation-worker (kafka) stopped")
