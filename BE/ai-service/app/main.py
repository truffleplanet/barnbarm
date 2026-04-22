from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError

from app.config.settings import settings
from app.api.routes.router import api_router
from app.common import ApiResponse, AppException

app = FastAPI(
    title=settings.app_name,
    description=settings.app_description,
    version=settings.app_version,
    debug=settings.debug,
)

app.include_router(router=api_router, prefix=settings.api_v1_prefix)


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
