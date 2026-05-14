from typing import Annotated, Any

from fastapi import APIRouter, File, Form, Header, UploadFile

from app.common.responses import ApiResponse, SuccessResponse
from app.models.records import CreateRecordResult, RecordStatusResult
from app.models.speech import WordPronunciationResult
from app.services.pronunciation_service import get_pronunciation_result, submit_pronunciation_job
from app.services.vad_service import preprocess_audio

pronunciation_router = APIRouter(prefix="/pronunciations", tags=["발음 연습 API"])


@pronunciation_router.post(
    "/records",
    summary="발음 평가 요청",
    description="WAV 음성 파일과 입력 텍스트를 받아 발음 평가를 요청하고 jobId를 반환합니다.",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["inputText", "analysisType", "audio"],
                        "properties": {
                            "inputText": {
                                "type": "string",
                                "description": "발음 평가 기준 문장",
                            },
                            "analysisType": {
                                "type": "string",
                                "description": "분석 유형",
                            },
                            "audio": {
                                "type": "string",
                                "format": "binary",
                                "description": "녹음한 음성 파일(WAV)",
                            },
                        },
                    }
                }
            },
        }
    },
)
async def create_pronunciation_record(
    inputText: Annotated[str, Form(description="발음 평가 기준 문장")],
    analysisType: Annotated[str, Form(description="분석 유형")],
    audio: Annotated[
        UploadFile,
        File(
            description="녹음한 음성 파일을 업로드하세요. Swagger UI에서 파일 선택 입력으로 표시됩니다.",
            media_type="audio/wav",
        ),
    ],
    x_user_national_code: Annotated[str | None, Header(alias="X-User-NationalCode")] = None,
) -> SuccessResponse[CreateRecordResult]:
    audio_bytes = await audio.read()
    processed_audio = preprocess_audio(audio_bytes)
    job_id = await submit_pronunciation_job(
        inputText, analysisType, processed_audio, l1=x_user_national_code
    )
    return ApiResponse.ok(CreateRecordResult(jobId=job_id))


@pronunciation_router.get(
    "/records/{job_id}",
    summary="발음 평가 결과 조회",
    description="jobId로 발음 평가 결과를 조회합니다. 처리 중이면 PENDING 상태를 반환합니다.",
)
async def get_pronunciation_record(job_id: str) -> SuccessResponse[Any]:
    job = await get_pronunciation_result(job_id)
    if job is None:
        return ApiResponse.ok(RecordStatusResult(status="PENDING"))
    word_results = [WordPronunciationResult(**w) for w in job.get("wordResults", [])]
    return ApiResponse.ok(word_results)
