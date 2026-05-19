"""Offline trace test for the L1-aware next_question weakness-injection
pipeline (Track-C verification — 2026-05-19).

The production wire-path is three handoffs:

  1. speech-worker → ai-service (Kafka ``speech_response``) — wordResults
     carrying ``feedback[].l1Signature`` / ``phonemeResults[].l1Signature``.
  2. ai-service ``conversation_service._store_latest_word_results`` →
     Redis ``conversation:weaknesses:{sessionId}``.
  3. Next turn — ai-service ``conversation_router`` calls
     ``get_session_word_results`` and republishes the list as
     ``priorWordResults`` in the next ``conversation_request``.
  4. conversation-worker ``_build_messages`` runs
     ``extract_user_weaknesses`` and injects the ``[학습자 정보]`` block
     into the LLM system prompt.

These tests exercise *the conversation-worker half* of that path (step
4) deterministically: we feed canned ``priorWordResults`` shapes per
L1 (VI / ZH / JA) and assert the system message that would reach the
LLM contains the right weakness label, signature code, and at least one
hint word.  Coverage of step 2/3 (Redis store/fetch) lives in
``BE/ai-service/tests/test_conversation_weakness_store.py``.

One scenario per L1 + one combined-cohort scenario (top-2 priority
across two signatures of the same L1) — enough to flush regressions
on either the label table or the prompt-block formatter without
duplicating the broader unit suite in ``test_weaknesses.py`` /
``test_pipeline.py``.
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
    """Capture-only stand-in for ``GemmaTutorClient.complete``.

    Stores the last ``messages`` argument so the test can assert what
    the LLM would have been called with.  ``next_question`` is canned
    rather than generated — the goal is to lock the *input* shape, not
    the LLM behavior.
    """

    def __init__(self, result: _FakeResult) -> None:
        self.result = result
        self.last_messages: list[dict] | None = None

    def complete(self, messages: list[dict]) -> tuple[str, _FakeResult]:
        self.last_messages = messages
        return "raw", self.result


def _patch_client(monkeypatch: pytest.MonkeyPatch, client: _FakeClient) -> None:
    monkeypatch.setattr(pipeline, "_client", client)
    monkeypatch.setattr(pipeline, "_get_client", lambda: client)


def _phoneme(canonical: str, sig: str, *, realized: str | None = None) -> dict:
    return {
        "canonical": canonical,
        "realized": realized,
        "isCorrect": False,
        "syllableIndex": 0,
        "errorForm": "OMISSION" if realized is None else "SUBSTITUTION",
        "l1Signature": sig,
    }


def _word(original: str, sig: str, *, canonical: str = "ㄹ", realized: str | None = None) -> dict:
    return {
        "original": original,
        "isCorrect": False,
        "feedback": [],
        "phonemeResults": [_phoneme(canonical, sig, realized=realized)],
    }


# ---------- Per-L1 trace ----------


def test_vi_coda_liquid_loss_surfaces_in_next_question_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vietnamese learner: 종성 ㄹ 탈락이 두 단어에 걸쳐 반복.

    Expected: weakness 라벨 '종성 ㄹ' + drill 힌트 '달/물/겨울' 이 system
    prompt 에 그대로 노출.
    """
    fake = _FakeClient(_FakeResult(score=80, description="잘했어요.",
                                   next_question="별 보러 어디 갈까요?"))
    _patch_client(monkeypatch, fake)

    prior = [
        _word("별", "VI_CODA_LIQUID_LOSS"),
        _word("물", "VI_CODA_LIQUID_LOSS"),
    ]
    req = ConversationRequest(
        jobId="vi-1",
        sessionId=1001,
        messages=[{"role": "assistant", "content": "어디 가세요?"}],
        userText="공원에 가요.",
        priorWordResults=prior,
        l1="VIETNAM",
    )
    asyncio.run(pipeline.process_conversation_request(req))

    sys_content = fake.last_messages[0]["content"]  # type: ignore[index]
    # 약점 블록 + 라벨 + 모국어 + 시그니처 코드
    assert "[학습자 정보]" in sys_content
    assert "베트남어" in sys_content
    assert "종성 ㄹ" in sys_content
    assert "VI_CODA_LIQUID_LOSS" in sys_content
    # 적어도 하나의 drill hint 가 노출 — LLM 이 다음 질문에 녹일 풀.
    assert any(w in sys_content for w in ["달", "물", "겨울", "하늘", "별"]), (
        "VI_CODA_LIQUID_LOSS 의 hint_words 중 최소 하나는 prompt 에 노출되어야 한다"
    )
    # 지시 추가 줄이 함께 — LLM 에게 약점 단어를 자연스럽게 녹이라고 명시.
    assert "[지시 추가]" in sys_content


def test_zh_laryngeal_3way_surfaces_in_next_question_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chinese learner: 평·경·격 3중 대립 혼동이 두 turn 에 걸쳐 반복."""
    fake = _FakeClient(_FakeResult(score=75, description="좋아요.",
                                   next_question="다시 한 번 말씀해 보시겠어요?"))
    _patch_client(monkeypatch, fake)

    prior = [
        _word("가", "ZH_LARYNGEAL_3WAY_CONFUSION", canonical="ㄱ", realized="ㄲ"),
        _word("커", "ZH_LARYNGEAL_3WAY_CONFUSION", canonical="ㅋ", realized="ㄱ"),
    ]
    req = ConversationRequest(
        jobId="zh-1",
        sessionId=1002,
        messages=[{"role": "assistant", "content": "주문하시겠어요?"}],
        userText="가커피 한 잔 주세요.",
        priorWordResults=prior,
        l1="CHINA",
    )
    asyncio.run(pipeline.process_conversation_request(req))

    sys_content = fake.last_messages[0]["content"]  # type: ignore[index]
    assert "[학습자 정보]" in sys_content
    assert "중국어" in sys_content
    assert "평·경·격 구분" in sys_content
    assert "ZH_LARYNGEAL_3WAY_CONFUSION" in sys_content
    # ZH_LARYNGEAL_3WAY_CONFUSION 의 drill 풀 중 최소 하나.
    assert any(w in sys_content for w in ["가구", "카구", "까구", "달다", "딸다", "탈다"])


def test_ja_vowel_epenthesis_surfaces_in_next_question_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Japanese learner: 자음+모음 첨가 (받침 뒤 ウ 삽입)가 두 turn 반복."""
    fake = _FakeClient(_FakeResult(score=68, description="조금 더 자연스럽게요.",
                                   next_question="책 좋아하세요?"))
    _patch_client(monkeypatch, fake)

    prior = [
        _word(
            "책",
            "JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE",
            canonical="ㄱ",
            realized="ㅜ",
        ),
        _word(
            "밥",
            "JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE",
            canonical="ㅂ",
            realized="ㅜ",
        ),
    ]
    req = ConversationRequest(
        jobId="ja-1",
        sessionId=1003,
        messages=[{"role": "assistant", "content": "오늘 뭐 드셨어요?"}],
        userText="책을 읽으면서 밥을 먹었어요.",
        priorWordResults=prior,
        l1="JAPAN",
    )
    asyncio.run(pipeline.process_conversation_request(req))

    sys_content = fake.last_messages[0]["content"]  # type: ignore[index]
    assert "[학습자 정보]" in sys_content
    assert "일본어" in sys_content
    assert "모음 첨가" in sys_content
    assert "JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE" in sys_content
    assert any(w in sys_content for w in ["책", "밥", "컵", "한국", "맛"])


def test_top_two_signatures_appear_in_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Top-K=2 — 두 시그니처가 빈도순으로 모두 prompt 에 노출되는가."""
    fake = _FakeClient(_FakeResult(score=70, description="x", next_question="y"))
    _patch_client(monkeypatch, fake)

    # VI 학습자 — 종성 ㄹ 탈락이 더 빈번하고, 어두 평음 유성화가 그 다음.
    prior = [
        _word("별", "VI_CODA_LIQUID_LOSS"),
        _word("물", "VI_CODA_LIQUID_LOSS"),
        _word("달", "VI_CODA_LIQUID_LOSS"),
        _word(
            "가",
            "VI_INITIAL_PLAIN_VOICED",
            canonical="ㄱ",
            realized="ㄱ",
        ),
    ]
    req = ConversationRequest(
        jobId="vi-top2",
        sessionId=1004,
        messages=[{"role": "assistant", "content": "오늘 어디 가요?"}],
        userText="달이 예쁘니까 별 보러 가요.",
        priorWordResults=prior,
        l1="VIETNAM",
    )
    asyncio.run(pipeline.process_conversation_request(req))

    sys_content = fake.last_messages[0]["content"]  # type: ignore[index]
    # 둘 다 prompt 에 등장
    assert "VI_CODA_LIQUID_LOSS" in sys_content
    assert "VI_INITIAL_PLAIN_VOICED" in sys_content
    # 빈도 높은 시그니처가 먼저 — index 순서 검증.
    idx_top = sys_content.index("VI_CODA_LIQUID_LOSS")
    idx_runner = sys_content.index("VI_INITIAL_PLAIN_VOICED")
    assert idx_top < idx_runner, (
        "Top-K 정렬이 빈도-내림차순이어야 한다 — "
        "VI_CODA_LIQUID_LOSS(3) 가 VI_INITIAL_PLAIN_VOICED(1) 보다 먼저 와야 함"
    )


def test_no_l1_code_still_injects_weakness_block(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """l1 미지정 학습자라도 약점이 분명하면 prompt 주입은 유지.

    회귀 가드: 모국어 라인만 빠지고 약점 라벨/힌트는 그대로 노출.
    """
    fake = _FakeClient(_FakeResult(score=70, description="x", next_question="y"))
    _patch_client(monkeypatch, fake)
    prior = [_word("별", "VI_CODA_LIQUID_LOSS")]
    req = ConversationRequest(
        jobId="no-l1",
        sessionId=1005,
        messages=[{"role": "assistant", "content": "안녕하세요"}],
        userText="별이 예뻐요.",
        priorWordResults=prior,
        l1=None,
    )
    asyncio.run(pipeline.process_conversation_request(req))
    sys_content = fake.last_messages[0]["content"]  # type: ignore[index]
    assert "[학습자 정보]" in sys_content
    assert "VI_CODA_LIQUID_LOSS" in sys_content
    # L1 라인 자체는 없음.
    assert "모국어:" not in sys_content


def test_history_and_user_text_passed_after_system_prompt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """약점이 주입되어도 history / userText 순서는 유지.

    Track-C 회귀 가드 — LLM 에게 가는 messages 배열의 첫 원소는 system,
    마지막은 user, 가운데는 prior history.
    """
    fake = _FakeClient(_FakeResult(score=80, description="x", next_question="y"))
    _patch_client(monkeypatch, fake)
    prior = [_word("별", "VI_CODA_LIQUID_LOSS")]
    req = ConversationRequest(
        jobId="order-check",
        sessionId=1006,
        messages=[
            {"role": "assistant", "content": "어디 가세요?"},
            {"role": "user", "content": "공원이요."},
            {"role": "assistant", "content": "오늘 날씨 좋네요."},
        ],
        userText="별 보러 가요.",
        priorWordResults=prior,
        l1="VIETNAM",
    )
    asyncio.run(pipeline.process_conversation_request(req))

    msgs = fake.last_messages
    assert msgs is not None
    assert msgs[0]["role"] == "system"
    assert "[학습자 정보]" in msgs[0]["content"]
    assert msgs[-1] == {"role": "user", "content": "별 보러 가요."}
    # History 순서 보존
    assert [m["role"] for m in msgs[1:-1]] == ["assistant", "user", "assistant"]
