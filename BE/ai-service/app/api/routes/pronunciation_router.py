from typing import Any

from fastapi import APIRouter, File, Form, UploadFile

from app.common.responses import ApiResponse, SuccessResponse
from app.models.records import CreateRecordResult, RecordStatusResult
from app.services.pronunciation_service import get_pronunciation_result, submit_pronunciation_job
from app.services.vad_service import preprocess_audio

pronunciation_router = APIRouter(prefix="/pronunciation", tags=["발음 연습 API"])


@pronunciation_router.post(
    "/records",
    summary="발음 평가 요청",
    description="WAV 음성 파일과 입력 텍스트를 받아 발음 평가를 요청하고 jobId를 반환합니다.",
)
async def create_pronunciation_record(
    inputText: str = Form(...),
    analysisType: str = Form(...),
    audio: UploadFile = File(...),
) -> SuccessResponse[CreateRecordResult]:
    audio_bytes = await audio.read()
    processed_audio = preprocess_audio(audio_bytes)
    job_id = await submit_pronunciation_job(inputText, analysisType, processed_audio)
    return ApiResponse.ok(CreateRecordResult(jobId=job_id))


@pronunciation_router.get(
    "/records/{job_id}",
    summary="발음 평가 결과 조회",
    description="jobId로 발음 평가 결과를 조회합니다. 처리 중이면 PENDING 상태를 반환합니다.",
)
async def get_pronunciation_record(job_id: str) -> SuccessResponse[Any]:
    result = await get_pronunciation_result(job_id)
    if result is None:
        return ApiResponse.ok(RecordStatusResult(status="PENDING"))
    return ApiResponse.ok(result)
