import asyncio
import json
import logging
import random

from aiokafka import AIOKafkaConsumer

from app.config.settings import settings
from app.kafka.producer import publish

logger = logging.getLogger(__name__)

_MOCK_DATA: dict[str, list[tuple[str, str, str]]] = {
    "liaison": [
        ("밥을", "바블", "밥를"),
        ("꽃이", "꼬치", "꽃이"),
        ("닭을", "달글", "닭을"),
        ("옷을", "오슬", "옷을"),
        ("책을", "채글", "책을"),
    ],
    "nasalization": [
        ("국물", "궁물", "국물"),
        ("신라", "실라", "신라"),
        ("한마디", "한마디", "함마디"),
        ("박물관", "방물관", "박물관"),
    ],
    "tensification": [
        ("학교", "학꾜", "학교"),
        ("식당", "식땅", "식당"),
        ("독립", "동닙", "독립"),
    ],
    "default": [
        ("안녕하세요", "안녕하세요", "안녕하세요"),
        ("감사합니다", "감사합니다", "감사합니다"),
    ],
}

_FEEDBACK_TEMPLATES: dict[str, str] = {
    "liaison": "[Liaison] The correct pronunciation is '{standard}', but '{user}' was detected. Practice linking the final consonant smoothly into the following vowel.",
    "nasalization": "[Nasalization] The correct pronunciation is '{standard}', but '{user}' was detected. The final consonant should change to a nasal sound before a nasal consonant.",
    "tensification": "[Tensification] The correct pronunciation is '{standard}', but '{user}' was detected. The following consonant should be tensed after an obstruent.",
    "default": "The correct pronunciation is '{standard}', but '{user}' was detected. Please practice the pronunciation more carefully.",
}


def _generate_mock_response(message: dict) -> dict:
    job_id = message.get("jobId", "")
    analysis_type = (message.get("analysisType") or "default").lower()

    examples = _MOCK_DATA.get(analysis_type, _MOCK_DATA["default"])
    original, standard, wrong = random.choice(examples)

    is_correct = random.choice([True, False])
    user_pronunciation = standard if is_correct else wrong

    template = _FEEDBACK_TEMPLATES.get(analysis_type, _FEEDBACK_TEMPLATES["default"])
    content = template.format(standard=standard, user=user_pronunciation)

    return {
        "jobId": job_id,
        "original": original,
        "standardPronunciation": standard,
        "userPronunciation": user_pronunciation,
        "isCorrect": is_correct,
        "type": analysis_type.capitalize(),
        "content": content,
    }


async def _delayed_publish(message: dict) -> None:
    await asyncio.sleep(settings.mock_delay_seconds)
    response = _generate_mock_response(message)
    await publish(settings.kafka_speech_response_topic, response)


async def run_speech_worker() -> None:
    consumer = AIOKafkaConsumer(
        settings.kafka_speech_request_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=f"{settings.kafka_group_id}-speech",
        auto_offset_reset=settings.kafka_auto_offset_reset,
        enable_auto_commit=False,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )
    await consumer.start()
    logger.info(
        "Speech worker started, consuming from '%s' with group '%s' on '%s'",
        settings.kafka_speech_request_topic,
        f"{settings.kafka_group_id}-speech",
        settings.kafka_bootstrap_servers,
    )
    try:
        async for msg in consumer:
            job_id = msg.value.get("jobId")
            logger.info("Received speech_request: jobId=%s", job_id)
            try:
                await _delayed_publish(msg.value)
                await consumer.commit()
                logger.info("Committed speech_request offset: jobId=%s", job_id)
            except Exception:
                logger.exception("Error processing speech_request for jobId=%s", job_id)
    finally:
        await consumer.stop()
        logger.info("Speech worker stopped")
