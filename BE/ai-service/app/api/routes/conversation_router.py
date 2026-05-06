import base64
from typing import Any

from fastapi import APIRouter, File, Form, Query, UploadFile

from app.common.exceptions import AppException
from app.common.responses import ApiResponse, SuccessResponse
from app.config.settings import settings
from app.kafka.producer import publish
from app.models.conversation import ConversationAnalyzeResult, ConversationSessionResult, NextQuestionRequest, NextQuestionResult
from app.services.conversation_service import (
    create_analyze_job,
    create_conversation_session,
    get_analyze_result,
    get_conversation_session,
    save_next_question,
)
from app.services.vad_service import preprocess_audio

conversation_router = APIRouter(prefix="/conversations", tags=["Conversations"])


@conversation_router.post(
    "",
    summary="회화 세션 생성",
    description="카테고리를 전달하여 회화 상황 질문을 생성하고 세션 스토리지에 저장합니다.",
)
async def create_conversation(
    category: str = Query(..., description="상황 유형 (예: restaurant, airport)"),
) -> SuccessResponse[ConversationSessionResult]:
    result = await create_conversation_session(category)
    return ApiResponse.ok(result)


@conversation_router.post(
    "/analyze",
    summary="회화 답변 분석 요청",
    description="음성 파일과 세션 ID를 전달하여 발음 및 맥락 평가를 요청합니다. jobId를 반환하며 결과는 폴링으로 조회합니다.",
)
async def analyze_conversation(
    sessionId: int = Form(..., description="회화 세션 ID"),
    audio: UploadFile = File(..., description="답변 음성 파일 (WAV)"),
) -> SuccessResponse[ConversationAnalyzeResult]:
    session = await get_conversation_session(sessionId)
    if session is None:
        raise AppException(code="SESSION_NOT_FOUND", message="회화 세션을 찾을 수 없습니다.", status_code=404)

    audio_bytes = await audio.read()
    processed_audio = preprocess_audio(audio_bytes)

    # TODO: Whisper 기반 텍스트 변환
    user_text = "TODO: Whisper transcription"

    job_id = await create_analyze_job(sessionId, user_text)

    await publish(
        settings.kafka_conversation_request_topic,
        {
            "jobId": job_id,
            "sessionId": sessionId,
            "messages": session["messages"],
            "userText": user_text,
        },
    )

    await publish(
        settings.kafka_speech_request_topic,
        {
            "jobId": job_id,
            "inputText": user_text,
            "audio": base64.b64encode(processed_audio).decode("utf-8"),
        },
    )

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
