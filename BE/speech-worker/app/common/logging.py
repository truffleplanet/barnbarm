"""Structured logging — re-export ``bareun_common.logging_util`` (LS0).

speech-worker is part of the AI uv workspace (``bareun_common`` is a
local editable dependency, see ``pyproject.toml``), so we re-export the
LS0 contract helpers directly. Local-only ``configure_logging`` /
``RequestIdMiddleware`` extensions can live alongside in this module
without forking the contract.

If ``bareun_common.logging_util`` is not yet available (LS0 not landed),
falls back to a self-contained mirror so this worker still boots. The
mirror MUST stay byte-for-byte synced with LS0 — see
``AI/docs/contracts/logging-contracts.md`` §6.1.
"""

from __future__ import annotations

try:
    # Preferred path — single source of truth in bareun_common.
    from bareun_common.logging_util import (  # type: ignore[import]
        JsonFormatter,
        bind_job_id,
        bind_request_id,
        bind_session_id,
        bind_syllable_index,
        bind_user_id,
        bind_word_index,
        clear_job_id,
        clear_request_id,
        clear_session_id,
        clear_syllable_index,
        clear_user_id,
        clear_word_index,
        configure_logging,
        current_context,
        get_logger,
    )

    try:  # merge_extra was added late; keep its absence non-fatal.
        from bareun_common.logging_util import merge_extra  # type: ignore[import]
    except ImportError:  # pragma: no cover — defensive

        def merge_extra(*dicts):  # type: ignore[no-redef]
            out = {}
            for d in dicts:
                if not d:
                    continue
                for k, v in d.items():
                    if v is None:
                        continue
                    out[k] = v
            return out

except ImportError:  # pragma: no cover — fallback for pre-LS0 environments.
    # Mirror of ``bareun_common.logging_util``. Keep in sync.
    import contextvars
    import json
    import logging
    import os
    import sys
    from datetime import datetime, timezone
    from typing import Any, Mapping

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

    _CONTEXT_KEYS: tuple[tuple[contextvars.ContextVar, str], ...] = (
        (_request_id_var, "requestId"),
        (_job_id_var, "jobId"),
        (_user_id_var, "userId"),
        (_session_id_var, "sessionId"),
        (_word_index_var, "wordIndex"),
        (_syllable_index_var, "syllableIndex"),
    )

    def _bind(var, value):
        if value is None:
            return None
        return var.set(value)

    def _clear(var, token):
        if token is None:
            return
        var.reset(token)

    def bind_request_id(request_id):
        return _bind(_request_id_var, request_id)

    def clear_request_id(token):
        _clear(_request_id_var, token)

    def bind_job_id(job_id):
        return _bind(_job_id_var, job_id)

    def clear_job_id(token):
        _clear(_job_id_var, token)

    def bind_user_id(user_id):
        return _bind(_user_id_var, user_id)

    def clear_user_id(token):
        _clear(_user_id_var, token)

    def bind_session_id(session_id):
        return _bind(_session_id_var, session_id)

    def clear_session_id(token):
        _clear(_session_id_var, token)

    def bind_word_index(word_index):
        return _bind(_word_index_var, word_index)

    def clear_word_index(token):
        _clear(_word_index_var, token)

    def bind_syllable_index(syllable_index):
        return _bind(_syllable_index_var, syllable_index)

    def clear_syllable_index(token):
        _clear(_syllable_index_var, token)

    def current_context():
        out = {}
        for var, json_key in _CONTEXT_KEYS:
            value = var.get()
            if value is None:
                continue
            out[json_key] = value
        return out

    def get_logger(name):
        return logging.getLogger(name)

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
            "taskName",
        }
    )

    def _json_default(obj):
        if isinstance(obj, (set, frozenset, tuple)):
            return list(obj)
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        return repr(obj)

    class JsonFormatter(logging.Formatter):  # type: ignore[no-redef]
        def format(self, record):  # noqa: A003
            payload = {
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
        def _format_time(record):
            dt = datetime.fromtimestamp(record.created, tz=timezone.utc)
            return (
                dt.strftime("%Y-%m-%dT%H:%M:%S.")
                + f"{dt.microsecond // 1000:03d}Z"
            )

    def configure_logging(level="INFO", json=True, stream=None):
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

    def merge_extra(*dicts):
        out = {}
        for d in dicts:
            if not d:
                continue
            for k, v in d.items():
                if v is None:
                    continue
                out[k] = v
        return out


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
