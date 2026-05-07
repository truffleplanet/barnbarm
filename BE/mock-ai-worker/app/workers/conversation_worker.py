import asyncio
import json
import logging
import random

from aiokafka import AIOKafkaConsumer

from app.config.settings import settings
from app.kafka.producer import publish

logger = logging.getLogger(__name__)

_CONTEXT_FEEDBACKS = [
    "상황에 잘 어울리는 자연스러운 표현입니다.",
    "의미는 전달되지만 더 자연스럽게 표현할 수 있습니다.",
    "이 상황에서는 좀 더 정중한 표현을 사용해보세요.",
    "김밥을 주문하는 상황에선 '김밥 한 줄 주세요'라는 표현이 적합합니다.",
    "격식 수준을 상황에 맞게 조정해보세요.",
]


def _grade_for(score: int) -> str:
    if score >= 90:
        return "우수"
    if score >= 70:
        return "좋음"
    if score >= 50:
        return "중간"
    return "나쁨"


def _generate_mock_response(message: dict) -> dict:
    job_id = message.get("jobId", "")
    user_answer = message.get("userText") or message.get("userAnswer") or ""

    score = random.randint(40, 95)

    return {
        "jobId": job_id,
        "userAnswer": user_answer,
        "contextEvaluation": {
            "score": score,
            "grade": _grade_for(score),
            "feedback": random.choice(_CONTEXT_FEEDBACKS),
        },
    }


async def _delayed_publish(message: dict) -> None:
    job_id = message.get("jobId", "")
    try:
        await asyncio.sleep(settings.mock_delay_seconds)
        response = _generate_mock_response(message)
        await publish(settings.kafka_conversation_response_topic, response)
    except asyncio.CancelledError:
        logger.warning("Delayed conversation_response cancelled: jobId=%s", job_id)
        raise
    except Exception:
        logger.exception("Failed to publish delayed conversation_response for jobId=%s", job_id)


async def run_conversation_worker() -> None:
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
        "Conversation worker started, consuming from '%s' with group '%s' on '%s' (delay=%.1fs)",
        settings.kafka_conversation_request_topic,
        f"{settings.kafka_group_id}-conversation",
        settings.kafka_bootstrap_servers,
        settings.mock_delay_seconds,
    )
    try:
        async for msg in consumer:
            job_id = msg.value.get("jobId")
            logger.info(
                "Received conversation_request: jobId=%s (scheduling publish in %.1fs)",
                job_id,
                settings.mock_delay_seconds,
            )
            task = asyncio.create_task(_delayed_publish(msg.value))
            pending.add(task)
            task.add_done_callback(pending.discard)
    finally:
        for task in list(pending):
            task.cancel()
        await consumer.stop()
        logger.info("Conversation worker stopped")
