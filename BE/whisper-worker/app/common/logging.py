"""Structured logging — thin re-export of ``bareun_common.logging_util``.

Same pattern as ``BE/speech-worker/app/common/logging.py``: prefer the
single-source helper from the AI workspace, fall back to a minimal local
formatter so the worker can still boot if the editable install path is
broken (e.g. someone runs ``python -m app.main`` outside ``uv``).
"""

from __future__ import annotations

try:
    from bareun_common.logging_util import (  # type: ignore[import]
        JsonFormatter,
        bind_job_id,
        bind_request_id,
        bind_session_id,
        clear_job_id,
        clear_request_id,
        clear_session_id,
        configure_logging,
        current_context,
        get_logger,
    )
except ImportError:  # pragma: no cover — defensive fallback only.
    import contextvars
    import json
    import logging
    import os
    import sys
    from datetime import datetime, timezone

    _request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
        "request_id", default=None
    )
    _job_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
        "job_id", default=None
    )
    _session_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
        "session_id", default=None
    )

    def _bind(var, value):
        if value is None:
            return None
        return var.set(value)

    def _clear(var, token):
        if token is None:
            return
        var.reset(token)

    def bind_request_id(value):
        return _bind(_request_id_var, value)

    def clear_request_id(token):
        _clear(_request_id_var, token)

    def bind_job_id(value):
        return _bind(_job_id_var, value)

    def clear_job_id(token):
        _clear(_job_id_var, token)

    def bind_session_id(value):
        return _bind(_session_id_var, value)

    def clear_session_id(token):
        _clear(_session_id_var, token)

    def current_context():
        out = {}
        for var, key in (
            (_request_id_var, "requestId"),
            (_job_id_var, "jobId"),
            (_session_id_var, "sessionId"),
        ):
            v = var.get()
            if v is not None:
                out[key] = v
        return out

    def get_logger(name):
        return logging.getLogger(name)

    class JsonFormatter(logging.Formatter):  # type: ignore[no-redef]
        def format(self, record):  # noqa: A003
            payload = {
                "timestamp": datetime.fromtimestamp(
                    record.created, tz=timezone.utc
                ).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "msg": record.getMessage(),
            }
            payload.update(current_context())
            for k, v in record.__dict__.items():
                if k.startswith("_") or v is None:
                    continue
                if k in {
                    "args", "msg", "levelname", "levelno", "pathname",
                    "filename", "module", "exc_info", "exc_text", "stack_info",
                    "lineno", "funcName", "created", "msecs", "relativeCreated",
                    "thread", "threadName", "processName", "process",
                    "asctime", "name", "taskName",
                }:
                    continue
                payload[k] = v
            return json.dumps(payload, ensure_ascii=False, default=str)

    def configure_logging(level="INFO", json=True, stream=None):
        effective = os.environ.get("BAREUN_LOG_LEVEL", level).upper()
        lvl = getattr(logging, effective, logging.INFO)
        root = logging.getLogger()
        root.setLevel(lvl)
        for h in list(root.handlers):
            root.removeHandler(h)
        h = logging.StreamHandler(stream if stream is not None else sys.stderr)
        h.setLevel(lvl)
        if json:
            h.setFormatter(JsonFormatter())
        else:
            h.setFormatter(
                logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
            )
        root.addHandler(h)


__all__ = [
    "JsonFormatter",
    "bind_job_id",
    "bind_request_id",
    "bind_session_id",
    "clear_job_id",
    "clear_request_id",
    "clear_session_id",
    "configure_logging",
    "current_context",
    "get_logger",
]
