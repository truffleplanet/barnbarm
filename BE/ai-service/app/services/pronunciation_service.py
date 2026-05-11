import base64
import uuid

from app.config.settings import settings
from app.kafka.producer import publish
from app.services.redis_service import get_job_result, set_job_result


async def submit_pronunciation_job(input_text: str, analysis_type: str, audio_bytes: bytes) -> str:
    job_id = str(uuid.uuid4())
    await set_job_result(job_id, {"status": "PENDING"})
    await publish(
        settings.kafka_topics.speech_request,
        {
            "jobId": job_id,
            "inputText": input_text,
            "analysisType": analysis_type,
            "audio": base64.b64encode(audio_bytes).decode("utf-8"),
        },
    )
    return job_id


async def get_pronunciation_result(job_id: str) -> dict | None:
    job = await get_job_result(job_id)
    if job is None or job.get("status") == "PENDING":
        return None
    return job
