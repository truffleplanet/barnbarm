import base64
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, File, Form, UploadFile

from app.common.responses import ApiResponse, SuccessResponse
from app.config.settings import settings
from app.kafka.producer import publish
from app.models.records import CreateRecordResult, RecordStatusResult
from app.models.speech import (
    PronunciationRequest,
    PronunciationResult,
    ScriptRefineRequest,
    ScriptRefineResult,
    WordPronunciationResult,
)
from app.services.redis_service import get_job_result, set_job_result
from app.services.speech_service import evaluate_pronunciation, get_pronunciation, refine_script
from app.services.vad_service import preprocess_audio
from app.services.whisper_service import transcribe

speech_router = APIRouter(prefix="/speech", tags=["Speech"])


async def _process_speech_record(job_id: str, input_text: str, processed_audio: bytes) -> None:
    user_text = await transcribe(processed_audio)
    word_results = await evaluate_pronunciation(input_text, user_text)
    await set_job_result(job_id, {
        "status": "DONE",
        "inputText": input_text,
        "userText": user_text,
        "wordResults": [w.model_dump() for w in word_results],
    })


@speech_router.post(
    "/scripts",
    summary="스크립트 맞춤법 교정",
    description=(
        "입력된 한국어 텍스트의 오탈자와 띄어쓰기를 AI로 교정합니다.\n\n"
        "- `original`: 교정 전 원본 텍스트\n"
        "- `processed`: 교정된 텍스트"
    ),
)
async def refine_script_handler(body: ScriptRefineRequest) -> SuccessResponse[ScriptRefineResult]:
    result = await refine_script(body.inputText)
    return ApiResponse.ok(result)


@speech_router.post(
    "",
    summary="한국어 표준 발음 변환",
    description=(
        "입력된 한국어 텍스트를 실제 발음(표준 발음법 적용)으로 변환합니다.\n\n"
        "- `original`: 변환 전 원본 텍스트\n"
        "- `pronunciation`: 발음 기호로 변환된 텍스트"
    ),
)
def get_pronunciation_handler(body: PronunciationRequest) -> SuccessResponse[PronunciationResult]:
    result = get_pronunciation(body.inputText)
    return ApiResponse.ok(result)


@speech_router.post(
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
                        "required": ["inputText", "audio"],
                        "properties": {
                            "inputText": {
                                "type": "string",
                                "description": "발음 평가 기준 문장",
                            },
                            "audio": {
                                "type": "string",
                                "format": "binary",
                                "description": "녹음한 음성 파일(WAV 권장)",
                            },
                        },
                    }
                }
            },
        }
    },
)
async def create_record(
    background_tasks: BackgroundTasks,
    inputText: Annotated[str, Form(description="발음 평가 기준 문장")],
    audio: Annotated[
        UploadFile,
        File(
            description="녹음한 음성 파일을 업로드하세요. Swagger UI에서 파일 선택 입력으로 표시됩니다.",
            media_type="audio/wav",
        ),
    ],
) -> SuccessResponse[CreateRecordResult]:
    audio_bytes = await audio.read()
    processed_audio = preprocess_audio(audio_bytes)
    job_id = str(uuid.uuid4())

    await set_job_result(job_id, {"status": "PENDING"})
    background_tasks.add_task(_process_speech_record, job_id, inputText, processed_audio)

    await publish(
        settings.kafka_topics.speech_request,
        {
            "jobId": job_id,
            "inputText": inputText,
            "audio": base64.b64encode(processed_audio).decode("utf-8"),
        },
    )

    return ApiResponse.ok(CreateRecordResult(jobId=job_id))


@speech_router.get(
    "/records/{job_id}",
    summary="발음 평가 결과 조회",
    description="jobId로 발음 평가 결과를 조회합니다. 처리 중이면 PENDING 상태를 반환합니다.",
)
async def get_record(job_id: str) -> SuccessResponse[Any]:
    job = await get_job_result(job_id)
    if job is None or job.get("status") == "PENDING":
        return ApiResponse.ok(RecordStatusResult(status="PENDING"))
    word_results = [WordPronunciationResult(**w) for w in job.get("wordResults", [])]
    return ApiResponse.ok(word_results)
