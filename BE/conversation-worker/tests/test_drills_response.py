"""conversation-worker drills 응답 명시 테스트.

``ConversationResponse.drills`` 필드가 명시적으로 정의되어 있고 (1) 기본값이
빈 리스트이며, (2) pipeline 이 채워서 반환할 수 있고, (3) Kafka 발행
페이로드에 포함됨을 검증한다.

ai-service consumer(``_handle_conversation_message``)가 ``drills`` 키를 읽어
``finalResult`` 에 포함하는 쪽은 ai-service 테스트에서 별도 검증한다.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import pytest

from app.core import pipeline
from app.core.models import ConversationRequest, ConversationResponse, DrillItem


# ---------- 모델 단위 테스트 ----------


def test_conversation_response_drills_defaults_to_empty_list() -> None:
    """ConversationResponse 생성 시 drills 기본값은 빈 리스트."""
    resp = ConversationResponse(
        jobId="j1",
        contextEvaluation=_make_evaluation(score=80),
        nextQuestion="어디 가세요?",
    )
    assert resp.drills == []


def test_conversation_response_accepts_drill_list() -> None:
    """DrillItem 리스트를 명시적으로 채울 수 있다."""
    drills = [
        DrillItem(canonical="ㄹ", realized="", exampleWords=["달", "물"]),
        DrillItem(canonical="ㄱ", realized="ㄲ", exampleWords=["가", "까"]),
    ]
    resp = ConversationResponse(
        jobId="j2",
        contextEvaluation=_make_evaluation(score=90),
        nextQuestion="감사합니다.",
        drills=drills,
    )
    assert len(resp.drills) == 2
    assert resp.drills[0].canonical == "ㄹ"
    assert resp.drills[1].exampleWords == ["가", "까"]


def test_drill_item_example_words_defaults_to_empty_list() -> None:
    """DrillItem.exampleWords 기본값은 빈 리스트."""
    item = DrillItem(canonical="ㄹ", realized="")
    assert item.exampleWords == []


def test_conversation_response_model_dump_includes_drills() -> None:
    """model_dump() 결과에 drills 키가 항상 포함된다 (빈 리스트여도)."""
    resp = ConversationResponse(
        jobId="j3",
        contextEvaluation=_make_evaluation(score=70),
        nextQuestion="고마워요.",
    )
    payload = resp.model_dump()
    assert "drills" in payload
    assert payload["drills"] == []


# ---------- pipeline 통합: process_conversation_request 반환값에 drills 포함 ----------


@dataclass
class _FakeResult:
    score: int
    description: str
    next_question: str


class _FakeClient:
    def __init__(self, result: _FakeResult) -> None:
        self.result = result

    def complete(self, messages: list[dict]) -> tuple[str, _FakeResult]:
        return "raw", self.result


def _patch_client(monkeypatch: pytest.MonkeyPatch, client: _FakeClient) -> None:
    monkeypatch.setattr(pipeline, "_client", client)
    monkeypatch.setattr(pipeline, "_get_client", lambda: client)


def test_pipeline_response_contains_drills_field(monkeypatch: pytest.MonkeyPatch) -> None:
    """process_conversation_request 반환 ConversationResponse 에 drills 필드가 있다."""
    fake = _FakeClient(_FakeResult(score=85, description="잘했어요", next_question="다음 질문?"))
    _patch_client(monkeypatch, fake)

    req = ConversationRequest(
        jobId="pipe-1",
        sessionId=200,
        messages=[{"role": "assistant", "content": "안녕하세요."}],
        userText="안녕하세요, 저는 민준이에요.",
    )
    resp = asyncio.run(pipeline.process_conversation_request(req))

    assert hasattr(resp, "drills"), "ConversationResponse 에 drills 속성이 있어야 한다"
    assert isinstance(resp.drills, list), "drills 는 리스트여야 한다"
    # pipeline 자체는 tutor LLM 결과만 사용하므로 drills 는 기본 빈 리스트.
    assert resp.drills == []


def test_pipeline_model_dump_includes_drills_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """kafka_worker 에서 ``response.model_dump()`` 호출 시 drills 키가 포함된다."""
    fake = _FakeClient(_FakeResult(score=75, description="ok", next_question="y"))
    _patch_client(monkeypatch, fake)

    req = ConversationRequest(
        jobId="dump-1", sessionId=201,
        messages=[{"role": "assistant", "content": "주문하시겠어요?"}],
        userText="아이스 아메리카노 주세요.",
    )
    resp = asyncio.run(pipeline.process_conversation_request(req))
    payload = resp.model_dump()

    assert "drills" in payload, "model_dump() 에 drills 키가 포함되어야 한다"
    assert payload["drills"] == []
    # 기존 키들도 유지.
    assert "jobId" in payload
    assert "contextEvaluation" in payload
    assert "nextQuestion" in payload


# ---------- helper ----------


from app.core.models import TutorEvaluation


def _make_evaluation(score: int) -> TutorEvaluation:
    if score >= 90:
        grade = "우수"
    elif score >= 70:
        grade = "좋음"
    elif score >= 50:
        grade = "중간"
    else:
        grade = "나쁨"
    return TutorEvaluation(score=score, grade=grade, feedback="테스트 피드백")
