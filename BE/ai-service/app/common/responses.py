from http import HTTPStatus
from typing import Any, Generic, TypeVar

from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field


T = TypeVar("T")

DEFAULT_SUCCESS_MESSAGE = "요청에 성공하였습니다."
DEFAULT_CREATED_MESSAGE = "생성에 성공하였습니다."


class SuccessResponse(BaseModel, Generic[T]):
    model_config = ConfigDict(populate_by_name=True)

    is_success: bool = Field(default=True, alias="isSuccess")
    message: str = DEFAULT_SUCCESS_MESSAGE
    result: T


class ErrorResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    is_success: bool = Field(default=False, alias="isSuccess")
    code: str
    message: str


class ApiResponse:
    @staticmethod
    def ok(result: T, message: str = DEFAULT_SUCCESS_MESSAGE) -> SuccessResponse[T]:
        return SuccessResponse[T](message=message, result=result)

    @staticmethod
    def created(result: T, message: str = DEFAULT_CREATED_MESSAGE) -> SuccessResponse[T]:
        return SuccessResponse[T](message=message, result=result)

    @staticmethod
    def no_content() -> Response:
        return Response(status_code=204)

    @staticmethod
    def fail(code: str, message: str, status_code: int = 400) -> JSONResponse:
        payload = ErrorResponse(code=code, message=message)
        return JSONResponse(status_code=status_code, content=payload.model_dump(by_alias=True))

    @staticmethod
    def http_error(status_code: int, message: str | None = None) -> JSONResponse:
        try:
            status = HTTPStatus(status_code)
            code = status.name
            default_message = status.phrase
        except ValueError:
            code = "HTTP_ERROR"
            default_message = "HTTP error"

        return ApiResponse.fail(code=code, message=message or default_message, status_code=status_code)
