import asyncio
import json
import logging
import random

from aiokafka import AIOKafkaConsumer

from app.config.settings import settings
from app.kafka.producer import publish

logger = logging.getLogger(__name__)

_FEEDBACK_POOL = [
    {"type": "연음 법칙", "content": "받침이 다음 음절 초성으로 이어지도록 발음하세요."},
    {"type": "경음화", "content": "앞 음절 받침 영향으로 된소리로 발음해야 합니다."},
    {"type": "비음화", "content": "비음 앞에서 비음으로 바뀌는 규칙을 적용하세요."},
    {"type": "격음화", "content": "ㅎ과 결합하여 거센소리로 발음해야 합니다."},
    {"type": "구개음화", "content": "'ㄷ', 'ㅌ'이 'ㅣ' 앞에서 'ㅈ', 'ㅊ'으로 바뀝니다."},
]


def _generate_word_results(input_text: str) -> list[dict]:
    words = input_text.split()
    results = []
    for word in words:
        is_correct = random.random() > 0.4
        results.append({
            "original": word,
            "standardPronunciation": word,
            "userPronunciation": word if is_correct else word[:-1] if len(word) > 1 else word,
            "isCorrect": is_correct,
            "feedback": [] if is_correct else [random.choice(_FEEDBACK_POOL)],
        })
    return results


def _generate_mock_response(message: dict) -> dict:
    job_id = message.get("jobId", "")
    input_text = message.get("inputText", "")
    return {
        "jobId": job_id,
        "wordResults": _generate_word_results(input_text),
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
