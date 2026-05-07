import asyncio
import json
import logging
import random

from aiokafka import AIOKafkaConsumer

from app.config.settings import settings
from app.kafka.producer import publish

logger = logging.getLogger(__name__)

_PRONUNCIATION_FEEDBACKS = [
    "전반적으로 발음이 매우 정확합니다.",
    "전반적으로 발음이 정확합니다. '김밥을'의 받침 연음 처리를 조금 더 신경써보세요.",
    "받침 연음에 주의하면 더 자연스럽게 들립니다.",
    "경음화 규칙에 유의하여 다시 연습해보세요.",
    "비음화 규칙을 다시 확인하고 발음을 점검해보세요.",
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

    score = random.randint(40, 95)

    return {
        "jobId": job_id,
        "pronunciationEvaluation": {
            "score": score,
            "grade": _grade_for(score),
            "feedback": random.choice(_PRONUNCIATION_FEEDBACKS),
        },
    }


async def _delayed_publish(message: dict) -> None:
    job_id = message.get("jobId", "")
    try:
        await asyncio.sleep(settings.mock_delay_seconds)
        response = _generate_mock_response(message)
        await publish(settings.kafka_speech_response_topic, response)
    except asyncio.CancelledError:
        logger.warning("Delayed speech_response cancelled: jobId=%s", job_id)
        raise
    except Exception:
        logger.exception("Failed to publish delayed speech_response for jobId=%s", job_id)


async def run_speech_worker() -> None:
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
        "Speech worker started, consuming from '%s' with group '%s' on '%s' (delay=%.1fs)",
        settings.kafka_speech_request_topic,
        f"{settings.kafka_group_id}-speech",
        settings.kafka_bootstrap_servers,
        settings.mock_delay_seconds,
    )
    try:
        async for msg in consumer:
            job_id = msg.value.get("jobId")
            logger.info(
                "Received speech_request: jobId=%s (scheduling publish in %.1fs)",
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
        logger.info("Speech worker stopped")
