import asyncio

# import base64  # TODO: AI Worker 연동 시 주석 해제
import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, File, Form, UploadFile

from app.common.responses import ApiResponse, SuccessResponse

# from app.config.settings import settings  # TODO: AI Worker 연동 시 주석 해제
# from app.kafka.producer import publish  # TODO: AI Worker 연동 시 주석 해제
from app.models.records import CreateRecordResult, RecordStatusResult
from app.services.redis_service import get_job_result, set_job_result
from app.services.vad_service import preprocess_audio

records_router = APIRouter(prefix="/speech", tags=["Speech Records"])

_DUMMY_RESULT = {
    "inputText": "안녕하세요",
    "pronunciationScore": 85,
    "evaluations": [
        {
            "isCorrect": True,
            "standardPronunciation": "안녕하세요",
            "userPronunciation": "안녕하세요",
            "feedback": [
                {"type": "LIAISON", "content": "연음 법칙이 올바르게 적용되었습니다."},
            ],
        }
    ],
}


async def _store_dummy_result_after_delay(job_id: str, delay: int = 5) -> None:
    await asyncio.sleep(delay)
    await set_job_result(job_id, _DUMMY_RESULT)


@records_router.post(
    "/records",
    summary="발음 평가 요청",
    description="WAV 음성 파일과 입력 텍스트를 받아 발음 평가를 요청하고 jobId를 반환합니다.",
)
async def create_record(
    background_tasks: BackgroundTasks,
    inputText: str = Form(...),
    audio: UploadFile = File(...),
) -> SuccessResponse[CreateRecordResult]:
    audio_bytes = await audio.read()
    processed_audio = preprocess_audio(audio_bytes)
    job_id = str(uuid.uuid4())

    # TODO: AI Worker로 Kafka 메시지 발행 (AI Worker 연동 시 아래 주석 해제)
    # await publish(
    #     settings.kafka_speech_request_topic,
    #     {
    #         "jobId": job_id,
    #         "inputText": inputText,
    #         "audio": base64.b64encode(processed_audio).decode("utf-8"),
    #     },
    # )

    background_tasks.add_task(_store_dummy_result_after_delay, job_id)

    return ApiResponse.ok(CreateRecordResult(jobId=job_id))


@records_router.get(
    "/records/{job_id}",
    summary="발음 평가 결과 조회",
    description="jobId로 발음 평가 결과를 조회합니다. 처리 중이면 PENDING 상태를 반환합니다.",
)
async def get_record(job_id: str) -> SuccessResponse[Any]:
    result = await get_job_result(job_id)
    if result is None:
        return ApiResponse.ok(RecordStatusResult(status="PENDING"))
    return ApiResponse.ok(result)
