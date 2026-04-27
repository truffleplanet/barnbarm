from fastapi import APIRouter

from app.common import ApiResponse, SuccessResponse
from app.models.speech import PronunciationRequest, PronunciationResult, ScriptRefineRequest, ScriptRefineResult
from app.services.speech_service import get_pronunciation, refine_script

speech_router = APIRouter(prefix="/speech", tags=["Speech"])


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
    "/",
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
