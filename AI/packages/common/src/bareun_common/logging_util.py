"""Structured logging helpers (stub for LS0).

본 모듈은 ``AI/docs/contracts/logging-contracts.md`` 의 동결 명세에 따른 헬퍼 stub이다.
실제 모든 AI 패키지 / 서비스에서의 도입은 후속 워크스트림(LS1, LS3)이 수행한다.

설계 원칙:
- import 부작용 0. ``configure_logging`` 은 명시 호출 시에만 root handler 설정
- 환경변수 ``BAREUN_LOG_LEVEL`` 존재 시 그 값으로 override
- ``JsonFormatter`` 는 stdlib ``logging.Formatter`` 서브클래스로 외부 의존성 없음
- ``bind_*`` 함수는 ``contextvars.Token`` 반환 → caller 가 try/finally 에서 reset

JSON 출력 필드 명명 규칙 (camelCase) 은 ``logging-contracts.md`` §3, §5 참조.
"""

from __future__ import annotations

import contextvars
import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any, Mapping

__all__ = [
    "JsonFormatter",
    "bind_job_id",
    "bind_request_id",
    "bind_session_id",
    "bind_syllable_index",
    "bind_user_id",
    "bind_word_index",
    "clear_job_id",
    "clear_request_id",
    "clear_session_id",
    "clear_syllable_index",
    "clear_user_id",
    "clear_word_index",
    "configure_logging",
    "current_context",
    "get_logger",
]


# --- contextvars (domain identifier catalog, see contracts §2, §5) ---
# 변수명은 PEP 8(snake_case), JSON 출력 키는 camelCase 로 변환.

_request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)
_job_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "job_id", default=None
)
_user_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "user_id", default=None
)
_session_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "session_id", default=None
)
_word_index_var: contextvars.ContextVar[int | None] = contextvars.ContextVar(
    "word_index", default=None
)
_syllable_index_var: contextvars.ContextVar[int | None] = contextvars.ContextVar(
    "syllable_index", default=None
)


# snake_case contextvar 이름 → JSON 출력 camelCase 키 매핑.
# JsonFormatter 가 record 직렬화 시 사용.
_CONTEXT_KEYS: tuple[tuple[contextvars.ContextVar, str], ...] = (
    (_request_id_var, "requestId"),
    (_job_id_var, "jobId"),
    (_user_id_var, "userId"),
    (_session_id_var, "sessionId"),
    (_word_index_var, "wordIndex"),
    (_syllable_index_var, "syllableIndex"),
)


# --- bind / clear helpers ---


def _bind(
    var: contextvars.ContextVar[Any], value: Any
) -> contextvars.Token | None:
    """공통 바인딩. ``value`` 가 ``None`` 이면 noop 으로 ``None`` 반환."""
    if value is None:
        return None
    return var.set(value)


def _clear(var: contextvars.ContextVar[Any], token: contextvars.Token | None) -> None:
    """공통 해제. ``token`` 이 ``None`` 이면 noop."""
    if token is None:
        return
    var.reset(token)


def bind_request_id(request_id: str | None) -> contextvars.Token | None:
    """현재 contextvars 컨텍스트에 ``requestId`` 를 바인딩한다.

    ``None`` 이면 noop. 반환된 토큰을 ``clear_request_id`` 에 넘겨야 함.
    """
    return _bind(_request_id_var, request_id)


def clear_request_id(token: contextvars.Token | None) -> None:
    _clear(_request_id_var, token)


def bind_job_id(job_id: str | None) -> contextvars.Token | None:
    return _bind(_job_id_var, job_id)


def clear_job_id(token: contextvars.Token | None) -> None:
    _clear(_job_id_var, token)


def bind_user_id(user_id: str | None) -> contextvars.Token | None:
    return _bind(_user_id_var, user_id)


def clear_user_id(token: contextvars.Token | None) -> None:
    _clear(_user_id_var, token)


def bind_session_id(session_id: str | None) -> contextvars.Token | None:
    return _bind(_session_id_var, session_id)


def clear_session_id(token: contextvars.Token | None) -> None:
    _clear(_session_id_var, token)


def bind_word_index(word_index: int | None) -> contextvars.Token | None:
    return _bind(_word_index_var, word_index)


def clear_word_index(token: contextvars.Token | None) -> None:
    _clear(_word_index_var, token)


def bind_syllable_index(syllable_index: int | None) -> contextvars.Token | None:
    return _bind(_syllable_index_var, syllable_index)


def clear_syllable_index(token: contextvars.Token | None) -> None:
    _clear(_syllable_index_var, token)


def current_context() -> dict[str, Any]:
    """현재 바인딩된 식별자 dict 를 반환 (JSON 출력 키 = camelCase)."""
    out: dict[str, Any] = {}
    for var, json_key in _CONTEXT_KEYS:
        value = var.get()
        if value is None:
            continue
        out[json_key] = value
    return out


# --- logger factory ---


def get_logger(name: str) -> logging.Logger:
    """표준 ``logging.getLogger`` 의 얇은 래퍼.

    호출 측은 ``logger = get_logger(__name__)`` 패턴을 권장한다.
    설정(레벨 / 핸들러)은 ``configure_logging`` 에서 일괄 처리하므로
    본 함수는 추가 부작용을 가지지 않는다.
    """
    return logging.getLogger(name)


# --- JSON formatter ---


# stdlib LogRecord 의 표준 속성 — 이들은 extra 로 옮겨지지 않아야 한다.
_LOG_RECORD_STANDARD_ATTRS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "message",
        "module",
        "msecs",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "thread",
        "threadName",
        "taskName",  # py3.12+
    }
)


class JsonFormatter(logging.Formatter):
    """LogRecord 를 ``logging-contracts.md`` §3 JSON schema 로 직렬화.

    출력 필드:
    - ``timestamp`` ISO 8601 UTC, 밀리초 포함, ``Z`` 접미
    - ``level``, ``logger``, ``msg``
    - 바인딩된 contextvars (camelCase)
    - extra dict (caller 가 ``logger.info(..., extra={...})`` 로 넘긴 값) — flat
    - 예외 정보가 있으면 ``exception`` 필드에 traceback 텍스트
    """

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        # 기본 필드 (스키마 §3.1)
        payload: dict[str, Any] = {
            "timestamp": self._format_time(record),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }

        # 컨텍스트 필드 (스키마 §3.2)
        payload.update(current_context())

        # extra (스키마 §3.3) — depth = 1 flat
        for key, value in record.__dict__.items():
            if key in _LOG_RECORD_STANDARD_ATTRS:
                continue
            if key.startswith("_"):
                continue
            if value is None:
                continue
            # context key 가 extra 로 다시 들어오면 caller 의 값을 우선
            payload[key] = value

        # 예외 traceback
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        elif record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)

        return json.dumps(payload, ensure_ascii=False, default=_json_default)

    @staticmethod
    def _format_time(record: logging.LogRecord) -> str:
        # record.created (unix epoch float) → ISO 8601 UTC, ms 정밀도
        dt = datetime.fromtimestamp(record.created, tz=timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def _json_default(obj: Any) -> Any:
    """json.dumps fallback — 알 수 없는 타입은 repr 로 폴백."""
    if isinstance(obj, (set, frozenset, tuple)):
        return list(obj)
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    return repr(obj)


# --- configuration ---


def configure_logging(
    level: str = "INFO",
    json: bool = True,
    stream: Any = None,
) -> None:
    """루트 로거 설정. 명시 호출 시에만 동작 (import 부작용 0).

    Parameters
    ----------
    level : str
        로그 레벨. 환경변수 ``BAREUN_LOG_LEVEL`` 이 있으면 그 값으로 override.
    json : bool
        True 이면 ``JsonFormatter``, False 이면 기본 텍스트 포맷 (로컬 디버깅용).
    stream :
        핸들러 stream. 기본 ``sys.stderr``.
    """
    effective_level_name = os.environ.get("BAREUN_LOG_LEVEL", level).upper()
    effective_level = getattr(logging, effective_level_name, logging.INFO)

    root = logging.getLogger()
    root.setLevel(effective_level)

    # 기존 핸들러 제거 (멱등 호출 보장 — 테스트 환경에서 누적 방지)
    for handler in list(root.handlers):
        root.removeHandler(handler)

    handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
    handler.setLevel(effective_level)

    if json:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)s %(name)s %(message)s"
            )
        )

    root.addHandler(handler)


# --- 편의: 명시적인 extra dict 빌더 ---


def merge_extra(*dicts: Mapping[str, Any] | None) -> dict[str, Any]:
    """여러 mapping 을 합쳐 extra dict 로 만든다. ``None`` / 빈 mapping 은 건너뜀.

    호출 측 인체공학용 helper — caller 의 모듈별 partial extra 와 호출별
    extra 를 합칠 때 사용:

        logger.info("...", extra=merge_extra({"phase": "asr"}, {"elapsedMs": 12}))
    """
    out: dict[str, Any] = {}
    for d in dicts:
        if not d:
            continue
        for k, v in d.items():
            if v is None:
                continue
            out[k] = v
    return out
