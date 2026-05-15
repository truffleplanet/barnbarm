import base64
import uuid

from app.config.settings import settings
from app.kafka.consumer import CURRENT_SCHEMA_VERSION
from app.kafka.producer import publish
from app.services.redis_service import get_job_result, set_job_result


async def submit_pronunciation_job(
    input_text: str,
    analysis_type: str,
    audio_bytes: bytes,
    l1: str | None = None,
) -> str:
    job_id = str(uuid.uuid4())
    await set_job_result(job_id, {"status": "PENDING"})
    # WS4 — schemaVersion=2를 요청 페이로드에도 실어 speech-worker가 응답 시
    # 동일 버전으로 회신할 수 있도록 한다(consumer는 응답 측에서 다시 검증).
    payload: dict = {
        "jobId": job_id,
        "schemaVersion": CURRENT_SCHEMA_VERSION,
        "inputText": input_text,
        "analysisType": analysis_type,
        "audio": base64.b64encode(audio_bytes).decode("utf-8"),
    }
    if l1:
        payload["l1"] = l1
    await publish(settings.kafka_topics.speech_request, payload)
    return job_id


async def get_pronunciation_result(job_id: str) -> dict | None:
    job = await get_job_result(job_id)
    if job is None or job.get("status") == "PENDING":
        return None
    return job
