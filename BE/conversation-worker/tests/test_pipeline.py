"""Pipeline contract tests.

The goal here is to lock in the kafka-payload-in / kafka-payload-out
shape so the ai-service consumer (which reads ``contextEvaluation`` +
``nextQuestion``) keeps working even if we swap the LLM backend later.

We monkey-patch the GemmaTutorClient inside the pipeline module so no
HTTP / llama-server is needed.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import pytest

from app.core import pipeline
from app.core.models import ConversationRequest


@dataclass
class _FakeResult:
    score: int
    description: str
    next_question: str


class _FakeClient:
    def __init__(self, result: _FakeResult) -> None:
        self.result = result
        self.last_messages: list[dict] | None = None

    def complete(self, messages: list[dict]) -> tuple[str, _FakeResult]:
        self.last_messages = messages
        return "raw", self.result


def _patch_client(monkeypatch: pytest.MonkeyPatch, client: _FakeClient) -> None:
    monkeypatch.setattr(pipeline, "_client", client)
    monkeypatch.setattr(pipeline, "_get_client", lambda: client)


def test_response_shape_matches_ai_service_consumer(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeClient(_FakeResult(score=85, description="좋아요", next_question="그럼 음료는요?"))
    _patch_client(monkeypatch, fake)

    req = ConversationRequest(
        jobId="job-1",
        sessionId=42,
        messages=[{"role": "assistant", "content": "안녕하세요, 어서 오세요."}],
        userText="안녕하세요, 두 명이에요.",
    )
    resp = asyncio.run(pipeline.process_conversation_request(req))

    # Inner contextEvaluation keys must match mock-ai-worker's contract
    # (BE/mock-ai-worker/app/workers/conversation_worker.py): score / grade / feedback.
    # Outer keys (jobId / contextEvaluation / nextQuestion) match the ai-service
    # consumer in BE/ai-service/app/kafka/consumer.py.
    payload = resp.model_dump()
    assert payload["jobId"] == "job-1"
    assert payload["contextEvaluation"]["score"] == 85
    assert payload["contextEvaluation"]["grade"] == "좋음"  # 70~89 → 좋음
    assert payload["contextEvaluation"]["feedback"] == "좋아요"
    assert payload["nextQuestion"] == "그럼 음료는요?"


def test_grade_thresholds_match_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    # mock-ai-worker의 _grade_for 임계값과 동일해야 FE 연동 시 토글 무관.
    cases = [(95, "우수"), (90, "우수"), (89, "좋음"), (70, "좋음"), (69, "중간"),
             (50, "중간"), (49, "나쁨"), (0, "나쁨")]
    for score, expected in cases:
        fake = _FakeClient(_FakeResult(score=score, description="x", next_question="y"))
        _patch_client(monkeypatch, fake)
        req = ConversationRequest(jobId="g", sessionId=1, messages=[], userText="t")
        resp = asyncio.run(pipeline.process_conversation_request(req))
        assert resp.contextEvaluation.grade == expected, f"score={score}"


def test_system_prompt_is_prepended(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _FakeClient(_FakeResult(score=10, description="x", next_question="y"))
    _patch_client(monkeypatch, fake)

    req = ConversationRequest(
        jobId="job-2",
        sessionId=1,
        messages=[
            {"role": "assistant", "content": "안녕하세요!"},
            {"role": "user", "content": "안녕하세요."},
            {"role": "assistant", "content": "이름이 어떻게 되세요?"},
        ],
        userText="제 이름은 민준이에요.",
    )
    asyncio.run(pipeline.process_conversation_request(req))

    msgs = fake.last_messages
    assert msgs is not None
    # System prompt must be first; user's latest turn must be last.
    assert msgs[0]["role"] == "system"
    assert msgs[-1] == {"role": "user", "content": "제 이름은 민준이에요."}
    # History from the request is preserved in order.
    assert [m["role"] for m in msgs[1:-1]] == ["assistant", "user", "assistant"]


def test_no_priorWordResults_keeps_base_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    # 회귀 가드: priorWordResults/l1 모두 없을 때 기존 SYSTEM_PROMPT 그대로여야.
    fake = _FakeClient(_FakeResult(score=70, description="x", next_question="y"))
    _patch_client(monkeypatch, fake)
    req = ConversationRequest(
        jobId="job-no-weak", sessionId=1,
        messages=[{"role": "assistant", "content": "안녕하세요"}],
        userText="안녕하세요.",
    )
    asyncio.run(pipeline.process_conversation_request(req))
    msgs = fake.last_messages
    assert msgs is not None
    assert "[학습자 정보]" not in msgs[0]["content"]


def test_priorWordResults_injects_weakness_into_system_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakeClient(_FakeResult(score=82, description="좋아요", next_question="좋아요, 그럼 다음은?"))
    _patch_client(monkeypatch, fake)

    prior = [
        {
            "original": "별",
            "isCorrect": False,
            "feedback": [],
            "phonemeResults": [{
                "canonical": "ㄹ", "realized": None, "isCorrect": False,
                "syllableIndex": 0, "errorForm": "OMISSION",
                "l1Signature": "VI_CODA_LIQUID_LOSS",
            }],
        },
        {
            "original": "물",
            "isCorrect": False,
            "feedback": [],
            "phonemeResults": [{
                "canonical": "ㄹ", "realized": None, "isCorrect": False,
                "syllableIndex": 0, "errorForm": "OMISSION",
                "l1Signature": "VI_CODA_LIQUID_LOSS",
            }],
        },
    ]
    req = ConversationRequest(
        jobId="job-weak", sessionId=2,
        messages=[{"role": "assistant", "content": "어디 가세요?"}],
        userText="별 보러 가요.",
        priorWordResults=prior,
        l1="VIETNAM",
    )
    asyncio.run(pipeline.process_conversation_request(req))
    sys_content = fake.last_messages[0]["content"]  # type: ignore[index]
    assert "[학습자 정보]" in sys_content
    assert "베트남어" in sys_content
    assert "종성 ㄹ" in sys_content
    assert "VI_CODA_LIQUID_LOSS" in sys_content


def test_priorWordResults_with_no_signature_falls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # wordResults 가 와도 l1Signature 가 하나도 없으면 prompt 는 base 로 유지.
    fake = _FakeClient(_FakeResult(score=70, description="x", next_question="y"))
    _patch_client(monkeypatch, fake)
    req = ConversationRequest(
        jobId="job-noop", sessionId=3,
        messages=[{"role": "assistant", "content": "안녕"}],
        userText="안녕하세요",
        priorWordResults=[{
            "original": "안녕", "isCorrect": True,
            "feedback": [], "phonemeResults": [],
        }],
        l1="VIETNAM",
    )
    asyncio.run(pipeline.process_conversation_request(req))
    assert "[학습자 정보]" not in fake.last_messages[0]["content"]  # type: ignore[index]
