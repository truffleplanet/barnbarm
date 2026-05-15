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

LS3: every message handler binds ``requestId`` / ``jobId`` into
contextvars for the duration of processing so any log line emitted by
the inner pipeline / model code automatically carries correlation IDs.
The response payload also echoes ``requestId`` back so ai-service can
re-bind it on the response side.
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
    clear_job_id,
    clear_request_id,
    get_logger,
)
from app.config.settings import settings
from app.core.models import SpeechRequest
from app.core.pipeline import process_speech_request
from app.kafka.producer import get_producer, publish, stop_producer

logger = get_logger(__name__)


async def _handle_message(payload: dict) -> None:
    job_id = payload.get("jobId", "")
    raw_request_id = payload.get("requestId")
    request_id = raw_request_id or str(uuid.uuid4())
    if not raw_request_id:
        logger.warning(
            "speech_request payload missing requestId, minted new one",
            extra={"jobId": job_id, "requestId": request_id},
        )

    rid_token = bind_request_id(request_id)
    jid_token = bind_job_id(str(job_id) if job_id else None)
    started = time.perf_counter()
    status = "ok"
    try:
        try:
            req = SpeechRequest.model_validate(payload)
        except ValidationError as e:
            status = "invalid"
            logger.warning(
                "invalid speech_request",
                extra={"errorCount": len(e.errors())},
            )
            return

        try:
            response = await process_speech_request(req)
        except Exception:
            status = "pipeline_error"
            logger.exception("pipeline failed")
            # Don't publish anything — ai-service expires the PENDING entry.
            # An empty wordResults would mark every word "correct", which
            # is worse than silence.
            return

        out = response.model_dump()
        # Echo correlation back so the consumer side can re-bind for
        # response handling. Producer also stamps it from contextvar,
        # but being explicit here documents the contract at the call
        # site.
        out["requestId"] = request_id
        await publish(settings.kafka_speech_response_topic, out)
    finally:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0)
        logger.info(
            "speech_request handled",
            extra={"elapsedMs": elapsed_ms, "status": status},
        )
        clear_job_id(jid_token)
        clear_request_id(rid_token)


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
        "speech-worker kafka consumer started",
        extra={
            "topic": settings.kafka_speech_request_topic,
            "groupId": f"{settings.kafka_group_id}-speech",
            "bootstrap": settings.kafka_bootstrap_servers,
        },
    )
    try:
        async for msg in consumer:
            payload = msg.value
            job_id = payload.get("jobId")
            request_id = payload.get("requestId")
            logger.info(
                "speech_request received",
                extra={
                    "jobId": job_id,
                    # Don't bind yet — handler scope owns the bind. Just
                    # surface for grep here so the receipt is visible.
                    "requestId": request_id,
                    "topic": settings.kafka_speech_request_topic,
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
        logger.info("speech-worker kafka consumer stopped")
