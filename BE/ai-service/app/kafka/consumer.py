import json
import logging

from aiokafka import AIOKafkaConsumer

from app.config.settings import settings
from app.services.conversation_service import apply_conversation_result, apply_speech_result
from app.services.redis_service import set_job_result

logger = logging.getLogger(__name__)


async def consume_speech_responses() -> None:
    consumer = AIOKafkaConsumer(
        settings.kafka_speech_response_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id="ai-service-speech-group",
        auto_offset_reset="latest",
    )
    await consumer.start()
    try:
        async for msg in consumer:
            try:
                data = json.loads(msg.value)
                job_id = data.get("jobId")
                if job_id:
                    result = {k: v for k, v in data.items() if k != "jobId"}
                    await set_job_result(job_id, result)
                result = data.get("result")
                if job_id and result is not None:
                    is_conversation_job = await apply_speech_result(job_id, result)
                    if not is_conversation_job:
                        await set_job_result(job_id, result)
            except Exception:
                logger.exception("speech_response 처리 중 오류 발생")
    finally:
        await consumer.stop()


async def consume_conversation_responses() -> None:
    consumer = AIOKafkaConsumer(
        settings.kafka_conversation_response_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id="ai-service-conversation-group",
        auto_offset_reset="latest",
    )
    await consumer.start()
    try:
        async for msg in consumer:
            try:
                data = json.loads(msg.value)
                job_id = data.get("jobId")
                if job_id:
                    conversation_result = {
                        "contextEvaluation": data.get("contextEvaluation"),
                        "nextQuestion": data.get("nextQuestion"),
                    }
                    await apply_conversation_result(job_id, conversation_result)
            except Exception:
                logger.exception("conversation_response 처리 중 오류 발생")
    finally:
        await consumer.stop()
