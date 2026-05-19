"""End-to-end offline trace: speech_result → Redis store → next-turn republish.

Couples the existing ``test_conversation_weakness_store`` unit suite to
the *full* round-trip the production wire-path actually exercises:

  1. speech-worker publishes ``speech_response`` carrying wordResults
     with ``feedback[].l1Signature`` / ``phonemeResults[].l1Signature``.
  2. ai-service consumer routes that into ``apply_speech_result`` →
     ``_finalize_if_complete`` → ``_store_latest_word_results``.
  3. Next-turn ``conversation_router`` calls ``get_session_word_results``
     and republishes the list as ``priorWordResults`` in the next
     ``conversation_request``.

We simulate step 1+2 with canned speech_result dicts (covering
VI / ZH / JA), then read the cache back and assert it round-trips
exactly the dicts the downstream conversation-worker will consume.

This complements ``BE/conversation-worker/tests/test_next_question_l1_trace.py``,
which exercises step 4 (prompt injection) — together the two
test files trace the full session-level injection path without touching
Kafka or Redis for real.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from app.services import conversation_service as svc


class _FakeRedis:
    """Minimal async Redis stand-in — only the ops the service touches."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int | None] = {}

    async def set(self, key: str, value: str, ex: int | None = None) -> None:
        self.store[key] = value
        self.ttls[key] = ex

    async def get(self, key: str) -> str | None:
        return self.store.get(key)

    async def delete(self, *keys: str) -> int:
        count = 0
        for k in keys:
            if k in self.store:
                del self.store[k]
                self.ttls.pop(k, None)
                count += 1
        return count


@pytest.fixture
def fake_redis(monkeypatch: pytest.MonkeyPatch) -> _FakeRedis:
    fake = _FakeRedis()
    monkeypatch.setattr(svc, "get_redis", lambda: fake)
    return fake


def _run(coro):
    return asyncio.run(coro)


def _vi_speech_result() -> dict:
    return {
        "wordResults": [
            {
                "original": "별",
                "standardPronunciation": "별",
                "userPronunciation": "벼",
                "isCorrect": False,
                "feedback": [
                    {
                        "type": "종성 ㄹ",
                        "content": "받침 ㄹ을 끝까지 닫아 주세요.",
                        "l1Signature": "VI_CODA_LIQUID_LOSS",
                    }
                ],
                "phonemeResults": [
                    {
                        "canonical": "ㄹ",
                        "realized": None,
                        "isCorrect": False,
                        "syllableIndex": 0,
                        "errorForm": "OMISSION",
                        "l1Signature": "VI_CODA_LIQUID_LOSS",
                    }
                ],
            }
        ],
        "drills": [{"canonical": "ㄹ", "realized": ""}],
        "highlights": [],
    }


def _zh_speech_result() -> dict:
    return {
        "wordResults": [
            {
                "original": "가",
                "isCorrect": False,
                "feedback": [],
                "phonemeResults": [
                    {
                        "canonical": "ㄱ",
                        "realized": "ㄲ",
                        "isCorrect": False,
                        "syllableIndex": 0,
                        "errorForm": "SUBSTITUTION",
                        "l1Signature": "ZH_LARYNGEAL_3WAY_CONFUSION",
                    }
                ],
            }
        ],
        "drills": [],
        "highlights": [],
    }


def _ja_speech_result() -> dict:
    return {
        "wordResults": [
            {
                "original": "책",
                "isCorrect": False,
                "feedback": [],
                "phonemeResults": [
                    {
                        "canonical": "ㄱ",
                        "realized": "ㅜ",
                        "isCorrect": False,
                        "syllableIndex": 0,
                        "errorForm": "INSERTION",
                        "l1Signature": "JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE",
                    }
                ],
            }
        ],
        "drills": [],
        "highlights": [],
    }


@pytest.mark.parametrize(
    "session_id, speech_result, expected_signature",
    [
        (2001, _vi_speech_result(), "VI_CODA_LIQUID_LOSS"),
        (2002, _zh_speech_result(), "ZH_LARYNGEAL_3WAY_CONFUSION"),
        (2003, _ja_speech_result(), "JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE"),
    ],
)
def test_speech_result_round_trips_with_signature(
    fake_redis: _FakeRedis,
    session_id: int,
    speech_result: dict,
    expected_signature: str,
) -> None:
    """speech_result.wordResults 가 Redis 에 들어갔다가 같은 모양으로 나와야 한다.

    그리고 그 출력은 conversation-worker 가 ``priorWordResults`` 로 받아
    ``extract_user_weaknesses`` 에 통과시킬 수 있는 dict 형식이어야 한다 —
    핵심 필드인 ``phonemeResults[].l1Signature`` (또는 ``feedback[].l1Signature``)
    가 살아 있어야 약점 라벨/시그니처 코드가 prompt 에 노출된다.
    """
    _run(svc._store_latest_word_results(session_id, speech_result))

    # 캐시 키 확인 — drills / highlights 는 떨어져 나가고 wordResults 만.
    raw = fake_redis.store[f"{svc._WEAKNESS_KEY_PREFIX}{session_id}"]
    cached = json.loads(raw)
    assert isinstance(cached, list)
    assert len(cached) == 1

    # 조회 — 다음 turn 의 conversation_router 가 호출.
    fetched = _run(svc.get_session_word_results(session_id))
    assert fetched == cached

    # 시그니처 보존 확인 — phonemeResults 와 feedback 중 어디에 있든 적어도 한 곳.
    word = fetched[0]
    sigs: list[str] = []
    for ph in (word.get("phonemeResults") or []):
        if isinstance(ph, dict) and ph.get("l1Signature"):
            sigs.append(ph["l1Signature"])
    for fb in (word.get("feedback") or []):
        if isinstance(fb, dict) and fb.get("l1Signature"):
            sigs.append(fb["l1Signature"])
    assert expected_signature in sigs, (
        f"기대 시그니처 {expected_signature} 가 Redis 라운드트립 후 보존되어야 한다 "
        f"(round-trip한 시그니처: {sigs})"
    )


def test_subsequent_turn_overwrites_cache(fake_redis: _FakeRedis) -> None:
    """매 turn 마다 가장 최신 wordResults 1건만 보관 — 누적 X.

    회귀 가드: 누적 카운트는 conversation-worker 가 빈도 계산에서 처리해야
    하므로 ai-service 쪽은 단일 turn 의 분석 결과만 들고 있어야 한다.
    """
    sid = 2010
    _run(svc._store_latest_word_results(sid, _vi_speech_result()))
    first = _run(svc.get_session_word_results(sid))
    assert first is not None
    assert first[0]["original"] == "별"

    # 다음 turn — 다른 단어 한 건.
    _run(svc._store_latest_word_results(sid, _zh_speech_result()))
    second = _run(svc.get_session_word_results(sid))
    assert second is not None
    assert len(second) == 1
    assert second[0]["original"] == "가"


def test_finalize_chain_writes_weakness_cache(fake_redis: _FakeRedis) -> None:
    """worker1+worker2 모두 완료 → _finalize_if_complete → cache 기록.

    job 라이프사이클 끝까지 통과해야 next-turn 약점 주입이 작동한다.
    Redis 만 fake 로 두고 나머지는 실제 함수 호출.
    """
    sid = 2020
    job_id = _run(svc.create_analyze_job(sid, "별 보러 가요."))
    assert job_id

    _run(svc.apply_conversation_result(
        job_id,
        {"contextEvaluation": {"score": 80, "grade": "좋음", "feedback": "good"},
         "nextQuestion": "어디로 가시나요?"},
    ))
    # 이 시점에 아직 worker2 미완료 → cache 비어야.
    assert f"{svc._WEAKNESS_KEY_PREFIX}{sid}" not in fake_redis.store

    is_conv = _run(svc.apply_speech_result(job_id, _vi_speech_result()))
    assert is_conv is True

    # 두 worker 모두 끝난 시점에서 _finalize_if_complete 가 cache 를 채움.
    fetched = _run(svc.get_session_word_results(sid))
    assert fetched is not None
    assert fetched[0]["original"] == "별"
    assert fetched[0]["phonemeResults"][0]["l1Signature"] == "VI_CODA_LIQUID_LOSS"
