"""Structured logging helpers — ai-service local mirror of
``bareun_common.logging_util`` (LS0).

ai-service runs Python 3.12 while ``bareun_common`` is pinned to
``>=3.11,<3.12`` (Hydra constraint), so we cannot ``uv add`` it directly.
Until the BE Python services join the AI uv workspace, we mirror the
LS0 helper here verbatim. The contract (``AI/docs/contracts/logging-contracts.md``)
is single source of truth — keep field names / behavior 100% in sync
with ``AI/packages/common/src/bareun_common/logging_util.py``.

This mirror has the same API surface (``configure_logging``,
``get_logger``, ``bind_request_id``/``clear_request_id``,
``bind_job_id``/``clear_job_id``, ``JsonFormatter``, ``current_context``)
so ai-service code can ``from app.common.logging import ...`` exactly
as if it were importing from ``bareun_common.logging_util``.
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
    "merge_extra",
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
    if value is None:
        return None
    return var.set(value)


def _clear(var: contextvars.ContextVar[Any], token: contextvars.Token | None) -> None:
    if token is None:
        return
    var.reset(token)


def bind_request_id(request_id: str | None) -> contextvars.Token | None:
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
    out: dict[str, Any] = {}
    for var, json_key in _CONTEXT_KEYS:
        value = var.get()
        if value is None:
            continue
        out[json_key] = value
    return out


# --- logger factory ---


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


# --- JSON formatter ---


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
    """LogRecord → JSON per ``AI/docs/contracts/logging-contracts.md`` §3."""

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        payload: dict[str, Any] = {
            "timestamp": self._format_time(record),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }

        payload.update(current_context())

        for key, value in record.__dict__.items():
            if key in _LOG_RECORD_STANDARD_ATTRS:
                continue
            if key.startswith("_"):
                continue
            if value is None:
                continue
            payload[key] = value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        elif record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)

        return json.dumps(payload, ensure_ascii=False, default=_json_default)

    @staticmethod
    def _format_time(record: logging.LogRecord) -> str:
        dt = datetime.fromtimestamp(record.created, tz=timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


def _json_default(obj: Any) -> Any:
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

    환경변수 ``BAREUN_LOG_LEVEL`` 이 있으면 그 값으로 override.
    """
    effective_level_name = os.environ.get("BAREUN_LOG_LEVEL", level).upper()
    effective_level = getattr(logging, effective_level_name, logging.INFO)

    root = logging.getLogger()
    root.setLevel(effective_level)

    for handler in list(root.handlers):
        root.removeHandler(handler)

    handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
    handler.setLevel(effective_level)

    if json:
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        )

    root.addHandler(handler)


def merge_extra(*dicts: Mapping[str, Any] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for d in dicts:
        if not d:
            continue
        for k, v in d.items():
            if v is None:
                continue
            out[k] = v
    return out
