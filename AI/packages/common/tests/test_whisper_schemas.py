"""Track Q — WhisperRequest / WhisperResponse 스키마 회귀.

whisper-worker 가 Kafka transport 로 전환되면서 추가된 신규 스키마.
운영 contract 의 wire 안정성을 보호하기 위한 최소 가드.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from bareun_common import (
    WhisperRequest,
    WhisperResponse,
    WhisperSegment,
)


class TestWhisperRequest:
    def test_minimal_payload(self) -> None:
        req = WhisperRequest(jobId="job-1", audio="aGVsbG8=")
        assert req.jobId == "job-1"
        assert req.audio == "aGVsbG8="
        # Defaults
        assert req.language == "ko"
        assert req.returnSegments is False
        assert req.requestId is None
        assert req.sessionId is None

    def test_session_id_accepts_int_or_str_or_none(self) -> None:
        # 회화 세션 id 가 int 로 들어오는 경우 (회화 라우터) + 일반 STT
        # 호출에서 미설정 (None) 모두 허용.
        for sid in (42, "sess-99", None):
            req = WhisperRequest(jobId="job-1", audio="aGVsbG8=", sessionId=sid)
            assert req.sessionId == sid

    def test_missing_audio_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            WhisperRequest(jobId="job-1")

    def test_missing_job_id_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            WhisperRequest(audio="aGVsbG8=")

    def test_full_payload_round_trip(self) -> None:
        # ai-service producer 가 채워서 publish 하는 풀 페이로드.
        payload = {
            "jobId": "job-abc",
            "requestId": "rid-1",
            "sessionId": 12,
            "audio": "AAAA",
            "language": "ko",
            "beamSize": 1,
            "returnSegments": True,
            "prompt": "회화 맥락 hint",
        }
        req = WhisperRequest.model_validate(payload)
        dumped = req.model_dump()
        assert dumped["jobId"] == "job-abc"
        assert dumped["requestId"] == "rid-1"
        assert dumped["sessionId"] == 12
        assert dumped["beamSize"] == 1
        assert dumped["returnSegments"] is True
        assert dumped["prompt"] == "회화 맥락 hint"


class TestWhisperResponse:
    def test_minimal_ok_payload(self) -> None:
        resp = WhisperResponse(jobId="job-1", text="안녕하세요", duration=1.5)
        assert resp.jobId == "job-1"
        assert resp.text == "안녕하세요"
        assert resp.error is None
        # Defaults — language ko, segments None.
        assert resp.language == "ko"
        assert resp.segments is None

    def test_error_payload_round_trip(self) -> None:
        # worker 에서 추론 실패 시: text 비어 있고 error 채워서 응답.
        payload = {
            "jobId": "job-1",
            "requestId": "rid-1",
            "text": "",
            "language": "ko",
            "duration": 0.0,
            "model": "",
            "error": "decode_failed",
        }
        resp = WhisperResponse.model_validate(payload)
        assert resp.error == "decode_failed"
        assert resp.text == ""

    def test_segments_round_trip(self) -> None:
        seg = WhisperSegment(start=0.0, end=1.5, text="안녕")
        resp = WhisperResponse(
            jobId="job-1",
            text="안녕",
            language="ko",
            duration=1.5,
            segments=[seg],
        )
        assert resp.segments is not None
        assert resp.segments[0].text == "안녕"
        assert resp.segments[0].start == 0.0
        # JSON wire 호환성 — model_dump 후 다시 validate 해도 동일.
        dumped = resp.model_dump()
        re_validated = WhisperResponse.model_validate(dumped)
        assert re_validated.segments is not None
        assert re_validated.segments[0].text == "안녕"
