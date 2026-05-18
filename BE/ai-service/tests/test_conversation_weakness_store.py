"""``conversation_service``의 wordResults 캐시 / 조회 / cleanup 단위 테스트.

실제 Redis 없이 in-memory 더미로 ``get_redis()``를 monkey-patch해 검증한다.
- ``_finalize_if_complete`` 가 끝난 직후 ``conversation:weaknesses:{id}`` 키에
  speech_result.wordResults 만 저장되는가
- ``get_session_word_results`` 가 그 값을 그대로 반환하는가
- ``expire_conversation_session`` 호출 시 weakness 키도 같이 비워지는가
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


def test_store_latest_word_results_writes_only_word_results(fake_redis: _FakeRedis) -> None:
    speech_result = {
        "wordResults": [
            {"original": "별", "isCorrect": False, "phonemeResults": [
                {"l1Signature": "VI_CODA_LIQUID_LOSS"}
            ]},
        ],
        # drills / notice 등은 캐시할 필요 없음 — 페이로드 최소화.
        "drills": [{"canonical": "rr", "realized": ""}],
    }
    _run(svc._store_latest_word_results(7, speech_result))
    raw = fake_redis.store[f"{svc._WEAKNESS_KEY_PREFIX}7"]
    decoded = json.loads(raw)
    assert isinstance(decoded, list)
    assert decoded[0]["original"] == "별"
    # drills 필드는 저장 안 됨.
    assert "drills" not in decoded[0]
    # TTL은 세션 TTL과 동일.
    assert fake_redis.ttls[f"{svc._WEAKNESS_KEY_PREFIX}7"] == svc._SESSION_TTL_SECONDS


def test_store_latest_word_results_skips_empty_list(fake_redis: _FakeRedis) -> None:
    _run(svc._store_latest_word_results(8, {"wordResults": []}))
    assert f"{svc._WEAKNESS_KEY_PREFIX}8" not in fake_redis.store


def test_store_latest_word_results_skips_missing_key(fake_redis: _FakeRedis) -> None:
    _run(svc._store_latest_word_results(9, {"someOtherKey": []}))
    assert f"{svc._WEAKNESS_KEY_PREFIX}9" not in fake_redis.store


def test_store_latest_word_results_skips_non_list(fake_redis: _FakeRedis) -> None:
    # speech_result.wordResults 가 dict 등 비정상 타입일 때 silent skip.
    _run(svc._store_latest_word_results(10, {"wordResults": "broken"}))
    assert f"{svc._WEAKNESS_KEY_PREFIX}10" not in fake_redis.store


def test_get_session_word_results_returns_list(fake_redis: _FakeRedis) -> None:
    payload = [{"original": "별", "isCorrect": False}]
    _run(svc._store_latest_word_results(11, {"wordResults": payload}))
    out = _run(svc.get_session_word_results(11))
    assert out == payload


def test_get_session_word_results_missing_returns_none(fake_redis: _FakeRedis) -> None:
    assert _run(svc.get_session_word_results(404)) is None


def test_get_session_word_results_corrupt_returns_none(fake_redis: _FakeRedis) -> None:
    fake_redis.store[f"{svc._WEAKNESS_KEY_PREFIX}12"] = "not json {"
    assert _run(svc.get_session_word_results(12)) is None


def test_expire_session_clears_weakness_cache(fake_redis: _FakeRedis) -> None:
    # 세션 + weakness 둘 다 채우고 expire 호출 — 둘 다 비워져야.
    fake_redis.store[f"{svc._SESSION_KEY_PREFIX}13"] = json.dumps({"messages": []})
    fake_redis.store[f"{svc._WEAKNESS_KEY_PREFIX}13"] = json.dumps([{"x": 1}])
    found = _run(svc.expire_conversation_session(13))
    assert found is True
    assert f"{svc._SESSION_KEY_PREFIX}13" not in fake_redis.store
    assert f"{svc._WEAKNESS_KEY_PREFIX}13" not in fake_redis.store


def test_expire_session_clears_weakness_even_when_session_absent(
    fake_redis: _FakeRedis,
) -> None:
    # 세션은 이미 사라졌고 weakness 만 남은 corner case — delete 자체는 무난해야.
    fake_redis.store[f"{svc._WEAKNESS_KEY_PREFIX}14"] = json.dumps([])
    found = _run(svc.expire_conversation_session(14))
    assert found is False  # 세션 키가 없었으니까
    # weakness 는 정리됨.
    assert f"{svc._WEAKNESS_KEY_PREFIX}14" not in fake_redis.store
