from fastapi import APIRouter, status

from app.common import ApiResponse, AppException, SuccessResponse


test_router = APIRouter(prefix="/test", tags=["Test"])


@test_router.get("/success")
def test_success() -> SuccessResponse[dict[str, str]]:
    return ApiResponse.ok({"field1": "필드1 예시", "field2": "필드2 예시"})


@test_router.get("/list")
def test_list() -> SuccessResponse[list[dict[str, str]]]:
    return ApiResponse.ok(
        [
            {"field1": "필드1 예시"},
            {"field1": "필드1 예시2"},
        ]
    )


@test_router.post("/created", status_code=status.HTTP_201_CREATED)
def test_created() -> SuccessResponse[dict[str, int]]:
    return ApiResponse.created({"id": 1})


@test_router.delete("/empty", status_code=status.HTTP_204_NO_CONTENT)
def test_empty():
    return ApiResponse.no_content()


@test_router.get("/error")
def test_error():
    raise AppException(
        code="INVALID_INPUT",
        message="입력 텍스트가 유효하지 않습니다.",
        status_code=status.HTTP_400_BAD_REQUEST,
    )
