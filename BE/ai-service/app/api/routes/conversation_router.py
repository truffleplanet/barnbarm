import base64
import time
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, Header, UploadFile
from prometheus_client import Histogram

from app.common.exceptions import AppException
from app.common.logging import bind_session_id, clear_session_id, get_logger
from app.common.responses import ApiResponse, SuccessResponse
from app.config.settings import settings
from app.kafka.consumer import CURRENT_SCHEMA_VERSION
from app.kafka.producer import publish
from app.models.conversation import ConversationAnalyzeResult, NextQuestionRequest, NextQuestionResult
from app.services.conversation_service import (
    create_analyze_job,
    expire_conversation_session,
    get_analyze_result,
    get_conversation_session,
    get_session_word_results,
    save_next_question,
)
from app.services.vad_service import preprocess_audio
from app.services.whisper_service import WhisperWorkerError, transcribe

logger = get_logger(__name__)

_PHASE_BUCKETS = (0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 8.0)
_analyze_phase_seconds = Histogram(
    "conversation_analyze_phase_seconds",
    "Wall-clock duration of phases in /conversations/analyze.",
    labelnames=("phase",),
    buckets=_PHASE_BUCKETS,
)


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

    # Bind sessionId for the lifetime of this handler so every downstream
    # log line (publish, transcribe, etc.) carries it via the formatter.
    session_token = bind_session_id(str(sessionId))
    try:
        t0 = time.perf_counter()
        audio_bytes = await audio.read()
        t_read = time.perf_counter()

        processed_audio = preprocess_audio(audio_bytes)
        t_preprocess = time.perf_counter()

        try:
            user_text = await transcribe(processed_audio)
        except WhisperWorkerError as exc:
            # Track K: Whisper STT 가 별도 RunPod Pod 에서 도는 만큼, 네트워크
            # 단절 / Pod down 시 silent 빈 문자열 반환은 위험 (사용자에게
            # "전혀 인식 안됨" 으로 보이고, 그 자체로 "잘못 발음한 것" 으로
            # 잘못 분석될 수 있음). 명시적 503 으로 폴백 — 호출자가 retry
            # 안내 UI 띄울 수 있게.
            #
            # ``exc.reason`` 으로 카테고리를 분리해 학습자가 "네트워크 문제"·
            # "분석 지연"·"음성 미감지" 를 구분할 수 있도록 코드/메시지를 분기.
            # 모두 동일 503 STT_UNAVAILABLE 로 묶으면 학습자가 원인을 못 잡고
            # 자기 발음 탓으로 오해할 위험이 크다.
            _stt_error_map: dict[str, tuple[str, str]] = {
                "timeout": (
                    "STT_TIMEOUT",
                    "음성 인식이 평소보다 오래 걸리고 있어요. 네트워크 상태를 확인하고 잠시 후 다시 시도해 주세요.",
                ),
                "empty": (
                    "STT_NO_SPEECH",
                    "음성이 감지되지 않았어요. 마이크가 켜져 있는지 확인하고 다시 녹음해 주세요.",
                ),
                "worker_error": (
                    "STT_FAILED",
                    "음성 인식 중 오류가 발생했어요. 잠시 후 다시 시도해 주세요.",
                ),
                "publish": (
                    "STT_UNAVAILABLE",
                    "음성 인식 서비스에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.",
                ),
            }
            code, message = _stt_error_map.get(
                getattr(exc, "reason", "unknown"),
                ("STT_UNAVAILABLE", "음성 인식 서비스에 일시적으로 연결할 수 없습니다."),
            )
            raise AppException(
                code=code,
                message=message,
                status_code=503,
            ) from exc
        t_transcribe = time.perf_counter()

        job_id = await create_analyze_job(sessionId, user_text)
        # 직전 turn 분석 wordResults 가 있으면 함께 실어보낸다 — 회화 워커가
        # 학습자 발음 약점을 prompt 에 주입할 수 있도록. 첫 답변(=Redis 캐시
        # 미스)에서는 None — 워커가 약점 없이 기존 prompt 로 폴백.
        prior_word_results = await get_session_word_results(sessionId)
        conversation_payload: dict = {
            "jobId": job_id,
            "sessionId": sessionId,
            "messages": session["messages"],
            "userText": user_text,
        }
        if prior_word_results is not None:
            conversation_payload["priorWordResults"] = prior_word_results
        if x_user_national_code:
            conversation_payload["l1"] = x_user_national_code
        await publish(
            settings.kafka_topics.conversation_request,
            conversation_payload,
        )
        speech_payload: dict = {
            "jobId": job_id,
            # Align with speech_router: explicit schemaVersion so the consumer
            # can classify phoneme-level response fields without auto-promotion.
            "schemaVersion": CURRENT_SCHEMA_VERSION,
            "inputText": user_text,
            "audio": base64.b64encode(processed_audio).decode("utf-8"),
        }
        if x_user_national_code:
            speech_payload["l1"] = x_user_national_code
        await publish(settings.kafka_topics.speech_request, speech_payload)
        t_publish = time.perf_counter()

        phases = {
            "read": t_read - t0,
            "preprocess": t_preprocess - t_read,
            "transcribe": t_transcribe - t_preprocess,
            "publish": t_publish - t_transcribe,
            "total": t_publish - t0,
        }
        for name, value in phases.items():
            _analyze_phase_seconds.labels(phase=name).observe(value)

        # camelCase + scalar fields per AI/docs/contracts/logging-contracts.md §3.3.
        # sessionId is already on every record via contextvar binding.
        logger.info(
            "conversation.analyze.done",
            extra={
                "jobId": job_id,
                "audioBytes": len(audio_bytes),
                "processedBytes": len(processed_audio),
                "userTextChars": len(user_text),
                "totalElapsedMs": round(phases["total"] * 1000.0),
                "phaseReadMs": round(phases["read"] * 1000.0),
                "phasePreprocessMs": round(phases["preprocess"] * 1000.0),
                "phaseTranscribeMs": round(phases["transcribe"] * 1000.0),
                "phasePublishMs": round(phases["publish"] * 1000.0),
            },
        )

        return ApiResponse.ok(ConversationAnalyzeResult(jobId=job_id))
    finally:
        clear_session_id(session_token)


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
