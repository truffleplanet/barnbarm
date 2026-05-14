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
