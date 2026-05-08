import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiokafka import AIOKafkaConsumer

from app.config.settings import settings
from app.services.conversation_service import apply_conversation_result, apply_speech_result
from app.services.redis_service import get_job_result, set_job_result

logger = logging.getLogger(__name__)


async def consume_speech_responses() -> None:
    await _consume_topic(
        topic=settings.kafka_topics.speech_response,
        group_id="ai-service-speech-group",
        handler=_handle_speech_message,
        error_log="speech_response 처리 중 오류 발생",
    )


async def consume_conversation_responses() -> None:
    await _consume_topic(
        topic=settings.kafka_topics.conversation_response,
        group_id="ai-service-conversation-group",
        handler=_handle_conversation_message,
        error_log="conversation_response 처리 중 오류 발생",
    )


async def _consume_topic(
    *,
    topic: str,
    group_id: str,
    handler: Callable[[dict[str, Any]], Awaitable[None]],
    error_log: str,
) -> None:
    consumer = AIOKafkaConsumer(
        topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=group_id,
        auto_offset_reset="latest",
    )
    await consumer.start()
    try:
        async for msg in consumer:
            try:
                data = json.loads(msg.value)
                await handler(data)
            except Exception:
                logger.exception(error_log)
    finally:
        await consumer.stop()


async def _handle_speech_message(data: dict[str, Any]) -> None:
    job_id = _get_job_id(data)
    if job_id is None:
        return

    # "result" 키(실제 음성 서비스) 또는 "pronunciationEvaluation" 키(mock) 모두 지원
    speech_result = data.get("result") or data.get("pronunciationEvaluation")
    if speech_result is None:
        speech_result = {key: value for key, value in data.items() if key != "jobId"}

    if not speech_result:
        return

    is_conversation_job = await apply_speech_result(job_id, speech_result)
    if not is_conversation_job:
        existing = await get_job_result(job_id)
        if existing and existing.get("status") == "DONE":
            return
        word_results = speech_result.get("wordResults", [])
        await set_job_result(job_id, {"status": "DONE", "wordResults": word_results})


async def _handle_conversation_message(data: dict[str, Any]) -> None:
    job_id = _get_job_id(data)
    if job_id is None:
        return

    conversation_result = {
        "contextEvaluation": data.get("contextEvaluation"),
        "nextQuestion": data.get("nextQuestion"),
    }
    await apply_conversation_result(job_id, conversation_result)


def _get_job_id(data: dict[str, Any]) -> str | None:
    job_id = data.get("jobId")
    if job_id:
        return job_id

    logger.warning("Kafka message skipped because jobId is missing: %s", data)
    return None
