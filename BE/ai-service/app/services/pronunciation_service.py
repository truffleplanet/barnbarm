import base64
import uuid

from app.config.settings import settings
from app.kafka.producer import publish
from app.services.redis_service import get_job_result


async def submit_pronunciation_job(input_text: str, analysis_type: str, audio_bytes: bytes) -> str:
    job_id = str(uuid.uuid4())
    await publish(
        settings.kafka_topics.speech_request,
        {
            "jobId": job_id,
            "referenceText": input_text,
            "analysisType": analysis_type,
            "audio": base64.b64encode(audio_bytes).decode("utf-8"),
        },
    )
    return job_id


async def get_pronunciation_result(job_id: str):
    return await get_job_result(job_id)
