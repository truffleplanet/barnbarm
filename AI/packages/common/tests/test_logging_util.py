"""Tests for ``bareun_common.logging_util`` (LS0 stub).

검증 범위:
- JsonFormatter 가 contracts §3 schema 를 충실히 따름
- contextvar bind / clear 가 정상 작동
- ``BAREUN_LOG_LEVEL`` 환경변수가 ``configure_logging`` 의 ``level`` 인자를 override
- ``configure_logging`` 멱등성 (handler 누적 X)
"""

from __future__ import annotations

import io
import json
import logging
import os
from contextlib import contextmanager

import pytest

from bareun_common.logging_util import (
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
    merge_extra,
)


@contextmanager
def captured_logger(level: int = logging.DEBUG):
    """단일 로거 + StringIO stream 핸들러를 임시로 부착."""
    buf = io.StringIO()
    handler = logging.StreamHandler(buf)
    handler.setLevel(level)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("test.logging_util.scoped")
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    try:
        yield logger, buf
    finally:
        logger.removeHandler(handler)


def _last_json_line(buf: io.StringIO) -> dict:
    lines = [line for line in buf.getvalue().splitlines() if line.strip()]
    assert lines, "no log line captured"
    return json.loads(lines[-1])


# --- JsonFormatter ---


def test_json_formatter_basic_fields():
    with captured_logger() as (logger, buf):
        logger.info("hello world")
    rec = _last_json_line(buf)
    assert rec["level"] == "INFO"
    assert rec["logger"] == "test.logging_util.scoped"
    assert rec["msg"] == "hello world"
    # timestamp 는 ISO 8601 UTC, ms 포함, Z 접미
    assert rec["timestamp"].endswith("Z")
    assert "T" in rec["timestamp"]
    # 컨텍스트 미바인딩 시 필드 미포함
    assert "requestId" not in rec
    assert "jobId" not in rec
    assert "userId" not in rec


def test_json_formatter_extra_fields_flat():
    with captured_logger() as (logger, buf):
        logger.info("phase done", extra={"phase": "asr", "elapsedMs": 142})
    rec = _last_json_line(buf)
    assert rec["phase"] == "asr"
    assert rec["elapsedMs"] == 142


def test_json_formatter_skips_none_extras():
    with captured_logger() as (logger, buf):
        logger.info("with none", extra={"phase": "asr", "elapsedMs": None})
    rec = _last_json_line(buf)
    assert rec["phase"] == "asr"
    assert "elapsedMs" not in rec  # None 값은 출력 생략


def test_json_formatter_includes_exception():
    with captured_logger() as (logger, buf):
        try:
            raise ValueError("boom")
        except ValueError:
            logger.warning("captured", exc_info=True)
    rec = _last_json_line(buf)
    assert rec["level"] == "WARN" or rec["level"] == "WARNING"
    assert "exception" in rec
    assert "ValueError" in rec["exception"]
    assert "boom" in rec["exception"]


def test_json_formatter_with_non_ascii():
    """한국어 msg 도 그대로 직렬화 (ensure_ascii=False)."""
    with captured_logger() as (logger, buf):
        logger.info("한국어 메시지")
    rec = _last_json_line(buf)
    assert rec["msg"] == "한국어 메시지"


# --- contextvars ---


def test_bind_request_id_round_trip():
    assert current_context() == {}
    token = bind_request_id("rid-abc")
    try:
        assert current_context() == {"requestId": "rid-abc"}
    finally:
        clear_request_id(token)
    assert current_context() == {}


def test_bind_all_identifiers_camelcase_keys():
    tokens = [
        bind_request_id("rid-1"),
        bind_job_id("job-1"),
        bind_user_id("user-42"),
        bind_session_id("sess-9"),
        bind_word_index(3),
        bind_syllable_index(1),
    ]
    try:
        ctx = current_context()
        assert ctx == {
            "requestId": "rid-1",
            "jobId": "job-1",
            "userId": "user-42",
            "sessionId": "sess-9",
            "wordIndex": 3,
            "syllableIndex": 1,
        }
    finally:
        clear_syllable_index(tokens[5])
        clear_word_index(tokens[4])
        clear_session_id(tokens[3])
        clear_user_id(tokens[2])
        clear_job_id(tokens[1])
        clear_request_id(tokens[0])
    assert current_context() == {}


def test_bind_none_is_noop():
    token = bind_request_id(None)
    assert token is None
    assert current_context() == {}
    # clear 도 None 토큰에 noop
    clear_request_id(None)


def test_context_appears_in_json_log():
    with captured_logger() as (logger, buf):
        token = bind_request_id("rid-xyz")
        job_token = bind_job_id("job-99")
        try:
            logger.info("with context", extra={"phase": "scoring"})
        finally:
            clear_job_id(job_token)
            clear_request_id(token)
    rec = _last_json_line(buf)
    assert rec["requestId"] == "rid-xyz"
    assert rec["jobId"] == "job-99"
    assert rec["phase"] == "scoring"


def test_context_isolated_after_clear():
    token = bind_request_id("rid-1")
    clear_request_id(token)
    with captured_logger() as (logger, buf):
        logger.info("after clear")
    rec = _last_json_line(buf)
    assert "requestId" not in rec


# --- get_logger ---


def test_get_logger_returns_named_logger():
    logger = get_logger("my.module.name")
    assert isinstance(logger, logging.Logger)
    assert logger.name == "my.module.name"


def test_get_logger_no_side_effects_on_root():
    """import / get_logger 만으로는 root 에 핸들러가 붙지 않아야 한다."""
    # configure_logging 이전엔 root 핸들러가 비어있어야 함 (또는 외부에서 붙은 것만)
    root = logging.getLogger()
    before = list(root.handlers)
    _ = get_logger("noop.test")
    assert list(root.handlers) == before


# --- configure_logging ---


def test_configure_logging_idempotent():
    """반복 호출해도 root 핸들러가 누적되지 않는다."""
    try:
        buf = io.StringIO()
        configure_logging(level="INFO", json=True, stream=buf)
        h1_count = len(logging.getLogger().handlers)
        configure_logging(level="INFO", json=True, stream=buf)
        h2_count = len(logging.getLogger().handlers)
        assert h1_count == h2_count == 1
    finally:
        # 깨끗하게 정리
        for h in list(logging.getLogger().handlers):
            logging.getLogger().removeHandler(h)


def test_configure_logging_env_override(monkeypatch: pytest.MonkeyPatch):
    """``BAREUN_LOG_LEVEL`` env 가 level 인자보다 우선."""
    try:
        monkeypatch.setenv("BAREUN_LOG_LEVEL", "DEBUG")
        buf = io.StringIO()
        configure_logging(level="INFO", json=True, stream=buf)
        assert logging.getLogger().level == logging.DEBUG
    finally:
        for h in list(logging.getLogger().handlers):
            logging.getLogger().removeHandler(h)


def test_configure_logging_json_off():
    """json=False 면 텍스트 포맷터 — JSON parse 시 실패해야 한다."""
    try:
        buf = io.StringIO()
        configure_logging(level="INFO", json=False, stream=buf)
        logger = logging.getLogger("test.text.fmt")
        logger.info("plain message")
        line = buf.getvalue()
        # text fmt 는 JSON parse 실패해야 함 (스키마 X)
        with pytest.raises(json.JSONDecodeError):
            json.loads(line)
        assert "plain message" in line
    finally:
        for h in list(logging.getLogger().handlers):
            logging.getLogger().removeHandler(h)


def test_configure_logging_writes_json_through_root():
    try:
        buf = io.StringIO()
        configure_logging(level="INFO", json=True, stream=buf)
        logger = logging.getLogger("test.root.json")
        token = bind_request_id("rid-root")
        try:
            logger.info("via root", extra={"status": "DONE"})
        finally:
            clear_request_id(token)
        rec = json.loads(buf.getvalue().splitlines()[-1])
        assert rec["msg"] == "via root"
        assert rec["status"] == "DONE"
        assert rec["requestId"] == "rid-root"
    finally:
        for h in list(logging.getLogger().handlers):
            logging.getLogger().removeHandler(h)


# --- merge_extra ---


def test_merge_extra_drops_none_and_empty():
    out = merge_extra({"a": 1}, None, {"b": 2}, {"c": None}, {})
    assert out == {"a": 1, "b": 2}


def test_merge_extra_later_overrides_earlier():
    out = merge_extra({"a": 1}, {"a": 2})
    assert out == {"a": 2}
