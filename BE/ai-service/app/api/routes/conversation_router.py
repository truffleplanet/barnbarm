import base64
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, Header, UploadFile

from app.common.exceptions import AppException
from app.common.responses import ApiResponse, SuccessResponse
from app.config.settings import settings
from app.kafka.producer import publish
from app.models.conversation import ConversationAnalyzeResult, NextQuestionRequest, NextQuestionResult
from app.services.conversation_service import (
    create_analyze_job,
    expire_conversation_session,
    get_analyze_result,
    get_conversation_session,
    save_next_question,
)
from app.services.vad_service import preprocess_audio
from app.services.whisper_service import transcribe

conversation_router = APIRouter(prefix="/conversations", tags=["회화 관련 API"])



@conversation_router.post(
    "/analyze",
    summary="회화 답변 분석 요청",
    description="음성 파일과 세션 ID를 전달하여 발음 및 맥락 평가를 요청합니다. jobId를 반환하며 결과는 폴링으로 조회합니다.",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["sessionId", "audio"],
                        "properties": {
                            "sessionId": {
                                "type": "integer",
                                "description": "회화 세션 ID",
                            },
                            "audio": {
                                "type": "string",
                                "format": "binary",
                                "description": "답변 음성 파일(WAV)",
                            },
                        },
                    }
                }
            },
        }
    },
)
async def analyze_conversation(
    sessionId: Annotated[int, Form(description="회화 세션 ID")],
    audio: Annotated[
        UploadFile,
        File(
            description="녹음한 음성 파일을 업로드하세요. Swagger UI에서 파일 선택 입력으로 표시됩니다.",
            media_type="audio/wav",
        ),
    ],
    x_user_national_code: Annotated[str | None, Header(alias="X-User-NationalCode")] = None,
) -> SuccessResponse[ConversationAnalyzeResult]:
    session = await get_conversation_session(sessionId)
    if session is None:
        raise AppException(code="SESSION_NOT_FOUND", message="회화 세션을 찾을 수 없습니다.", status_code=404)

    audio_bytes = await audio.read()
    # TODO: WAV 파일 전처리
    processed_audio = preprocess_audio(audio_bytes)

    # Fast whisper 호출
    user_text = await transcribe(processed_audio)

    # Job
    job_id = await create_analyze_job(sessionId, user_text)
    # 문맥 분석 요청 Job 발행
    await publish(
        settings.kafka_topics.conversation_request,
        {
            "jobId": job_id,
            "sessionId": sessionId,
            "messages": session["messages"],
            "userText": user_text,
        },
    )
    # 발음 분석 요청 Job 발행
    speech_payload: dict = {
        "jobId": job_id,
        "inputText": user_text,
        "audio": base64.b64encode(processed_audio).decode("utf-8"),
    }
    if x_user_national_code:
        speech_payload["l1"] = x_user_national_code
    await publish(settings.kafka_topics.speech_request, speech_payload)

    return ApiResponse.ok(ConversationAnalyzeResult(jobId=job_id))


@conversation_router.get(
    "/analyze/{job_id}",
    summary="분석 결과 조회",
    description="jobId로 분석 결과를 폴링합니다. PENDING(처리 중) / ERROR(만료 또는 없음) / DONE(완료) 상태를 반환합니다.",
)
async def get_conversation_analyze_result(job_id: str) -> SuccessResponse[Any]:
    result = await get_analyze_result(job_id)
    return ApiResponse.ok(result)


@conversation_router.post(
    "/next",
    summary="다음 질문 저장 및 조회",
    description="nextQuestion을 세션에 저장하고 다음 질문을 반환합니다.",
)
async def get_next_question(
    body: NextQuestionRequest,
) -> SuccessResponse[NextQuestionResult]:
    await save_next_question(body.sessionId, body.nextQuestion)
    return ApiResponse.ok(NextQuestionResult(sessionId=body.sessionId, question=body.nextQuestion))


@conversation_router.delete(
    "/{session_id}",
    summary="회화 세션 만료",
    description="세션 ID에 해당하는 Redis 세션 데이터를 즉시 삭제합니다.",
)
async def expire_conversation(session_id: int) -> SuccessResponse[None]:
    found = await expire_conversation_session(session_id)
    if not found:
        raise AppException(code="SESSION_NOT_FOUND", message="회화 세션을 찾을 수 없습니다.", status_code=404)
    return ApiResponse.ok(None)
