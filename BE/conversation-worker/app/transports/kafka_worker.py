"""Kafka transport — consumes conversation_request, publishes conversation_response.

Direct sibling of ``BE/speech-worker/app/transports/kafka_worker.py``. Each
incoming message spawns its own task so a slow tutor call doesn't block
new consumes; the inner GemmaTutorClient call is itself thread-offloaded
inside ``pipeline.process_conversation_request``.

On any exception we **don't publish anything** — same policy as
speech-worker. ai-service expires the PENDING entry after 60s
(``_JOB_PENDING_TTL`` in ``conversation_service.py``), so the user gets
a clean ERROR rather than a half-baked response.

LS3: binds ``requestId`` / ``jobId`` / ``sessionId`` for the duration
of each message so downstream pipeline + tutor logs carry correlation.
"""

from __future__ import annotations

import asyncio
import json
import time
import uuid

from aiokafka import AIOKafkaConsumer
from pydantic import ValidationError

from app.common.logging import (
    bind_job_id,
    bind_request_id,
    bind_session_id,
    clear_job_id,
    clear_request_id,
    clear_session_id,
    get_logger,
)
from app.config.settings import settings
from app.core.models import ConversationRequest
from app.core.pipeline import TutorParseError, process_conversation_request
from app.kafka.producer import get_producer, publish, stop_producer

logger = get_logger(__name__)


async def _handle_message(payload: dict) -> None:
    job_id = payload.get("jobId", "")
    session_id = payload.get("sessionId")
    raw_request_id = payload.get("requestId")
    request_id = raw_request_id or str(uuid.uuid4())
    if not raw_request_id:
        logger.warning(
            "conversation_request payload missing requestId, minted new one",
            extra={"jobId": job_id, "requestId": request_id},
        )

    rid_token = bind_request_id(request_id)
    jid_token = bind_job_id(str(job_id) if job_id else None)
    sid_token = bind_session_id(str(session_id) if session_id is not None else None)
    started = time.perf_counter()
    status = "ok"
    try:
        try:
            req = ConversationRequest.model_validate(payload)
        except ValidationError as e:
            status = "invalid"
            logger.warning(
                "invalid conversation_request",
                extra={"errorCount": len(e.errors())},
            )
            return

        try:
            response = await process_conversation_request(req)
        except TutorParseError:
            status = "tutor_parse_error"
            logger.exception("tutor JSON parse failed")
            return
        except Exception:
            status = "pipeline_error"
            logger.exception("pipeline failed")
            return

        out = response.model_dump()
        out["requestId"] = request_id
        await publish(settings.kafka_conversation_response_topic, out)
    finally:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0)
        logger.info(
            "conversation_request handled",
            extra={"elapsedMs": elapsed_ms, "status": status},
        )
        clear_session_id(sid_token)
        clear_job_id(jid_token)
        clear_request_id(rid_token)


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
        "conversation-worker kafka consumer started",
        extra={
            "topic": settings.kafka_conversation_request_topic,
            "groupId": f"{settings.kafka_group_id}-conversation",
            "bootstrap": settings.kafka_bootstrap_servers,
        },
    )
    try:
        async for msg in consumer:
            payload = msg.value
            job_id = payload.get("jobId")
            request_id = payload.get("requestId")
            logger.info(
                "conversation_request received",
                extra={
                    "jobId": job_id,
                    "requestId": request_id,
                    "topic": settings.kafka_conversation_request_topic,
                },
            )
            task = asyncio.create_task(_handle_message(payload))
            pending.add(task)
            task.add_done_callback(pending.discard)
    finally:
        for task in list(pending):
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        await consumer.stop()
        await stop_producer()
        logger.info("conversation-worker kafka consumer stopped")
