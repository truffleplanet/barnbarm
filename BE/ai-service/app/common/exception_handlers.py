from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError

from app.common.exceptions import AppException
from app.common.responses import ApiResponse


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppException)
    def handle_app_exception(_, exc: AppException):
        return ApiResponse.fail(code=exc.code, message=exc.message, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    def handle_validation_exception(_, __: RequestValidationError):
        return ApiResponse.fail(
            code="INVALID_INPUT",
            message="입력 텍스트가 유효하지 않습니다.",
            status_code=422,
        )

    @app.exception_handler(HTTPException)
    def handle_http_exception(_, exc: HTTPException):
        message = exc.detail if isinstance(exc.detail, str) else None
        return ApiResponse.http_error(status_code=exc.status_code, message=message)

    @app.exception_handler(Exception)
    def handle_unexpected_exception(_, __: Exception):
        return ApiResponse.fail(
            code="INTERNAL_SERVER_ERROR",
            message="서버 에러입니다.",
            status_code=500,
        )
