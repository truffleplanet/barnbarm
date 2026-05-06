import asyncio
import json
import logging
import random

from aiokafka import AIOKafkaConsumer

from app.config.settings import settings
from app.kafka.producer import publish

logger = logging.getLogger(__name__)

_CONTEXT_FEEDBACKS = [
    ("In this situation, your expression was natural and contextually appropriate.", "Good"),
    ("Your answer conveyed the right meaning but could sound more natural in this context.", "Fair"),
    ("Try using a more formal or polite expression for this situation.", "Fair"),
    ("This phrase fits well — well done!", "Good"),
    ("Consider adjusting the level of formality to match the situation better.", "Poor"),
]

_PRONUNCIATION_FEEDBACKS = [
    ("Pronunciation was clear and accurate throughout.", "Excellent"),
    ("Mostly accurate. Pay attention to the liaison of final consonants.", "Good"),
    ("Some pronunciation errors were detected. Keep practicing the highlighted sounds.", "Fair"),
    ("Good effort! Focus on the tensification rules for sharper consonants.", "Good"),
    ("Several sounds were unclear. Review the nasalization rules and try again.", "Fair"),
]

_NEXT_QUESTIONS = [
    "You are at a restaurant and want to ask for the bill. How would you say that?",
    "You need to ask a stranger for directions to the nearest subway station. What would you say?",
    "You want to politely decline an invitation from a colleague. How would you phrase it?",
    "You are calling a store to check if they have a specific item in stock. What would you say?",
    "You want to compliment your friend's cooking. How would you express that?",
]


def _generate_mock_response(message: dict) -> dict:
    job_id = message.get("jobId", "")
    user_answer = message.get("userAnswer", "")

    ctx_feedback, ctx_grade = random.choice(_CONTEXT_FEEDBACKS)
    pron_feedback, pron_grade = random.choice(_PRONUNCIATION_FEEDBACKS)

    return {
        "jobId": job_id,
        "userAnswer": user_answer,
        "contextEvaluation": {
            "score": random.randint(50, 100),
            "grade": ctx_grade,
            "feedback": ctx_feedback,
        },
        "pronunciationEvaluation": {
            "score": random.randint(50, 100),
            "grade": pron_grade,
            "feedback": pron_feedback,
        },
        "nextQuestion": random.choice(_NEXT_QUESTIONS),
    }


async def _delayed_publish(message: dict) -> None:
    await asyncio.sleep(settings.mock_delay_seconds)
    response = _generate_mock_response(message)
    await publish(settings.kafka_llm_response_topic, response)


async def run_llm_worker() -> None:
    consumer = AIOKafkaConsumer(
        settings.kafka_llm_request_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=f"{settings.kafka_group_id}-llm",
        auto_offset_reset=settings.kafka_auto_offset_reset,
        enable_auto_commit=False,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )
    await consumer.start()
    logger.info(
        "LLM worker started, consuming from '%s' with group '%s' on '%s'",
        settings.kafka_llm_request_topic,
        f"{settings.kafka_group_id}-llm",
        settings.kafka_bootstrap_servers,
    )
    try:
        async for msg in consumer:
            job_id = msg.value.get("jobId")
            logger.info("Received llm_request: jobId=%s", job_id)
            try:
                await _delayed_publish(msg.value)
                await consumer.commit()
                logger.info("Committed llm_request offset: jobId=%s", job_id)
            except Exception:
                logger.exception("Error processing llm_request for jobId=%s", job_id)
    finally:
        await consumer.stop()
        logger.info("LLM worker stopped")
