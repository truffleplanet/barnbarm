from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError

from app.common.exceptions import AppException
from app.common.logging import get_logger
from app.common.responses import ApiResponse

logger = get_logger(__name__)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppException)
    def handle_app_exception(_, exc: AppException):
        return ApiResponse.fail(code=exc.code, message=exc.message, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_exception(request: Request, exc: RequestValidationError):
        errors = exc.errors()
        # Keep a single-line summary; full ``errors`` list would dump
        # caller payload into the JSON formatter (contracts §3.4).
        logger.warning(
            "validation failed",
            extra={
                "method": request.method,
                "path": request.url.path,
                "contentType": request.headers.get("content-type", "none"),
                "errorCount": len(errors),
                "firstField": ".".join(str(loc) for loc in (errors[0].get("loc", []) if errors else [])),
            },
        )
        first = errors[0] if errors else {}
        field = ".".join(str(loc) for loc in first.get("loc", []))
        detail = first.get("msg", "")
        message = f"[{field}] {detail}" if field else detail
        return ApiResponse.fail(
            code="INVALID_INPUT",
            message=message or "입력값이 유효하지 않습니다.",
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
