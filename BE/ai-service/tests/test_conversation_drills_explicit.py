"""conversation drills 명시 응답 테스트.

ai-service conversation 응답 컨트랙트에 ``drills: list[DrillItem]``이 명시적으로
포함되는지 검증한다. 세 가지 케이스를 커버한다:

1. drills 가 채워진 conversation-worker 응답 → finalResult 에 포함
2. drills 가 빈 리스트인 응답 (conversation-worker 기본값)
3. drills 키 자체가 absent 인 legacy/mock 응답 → 빈 리스트로 폴백

이 테스트는 ``AI/docs/contracts/be-ai-contract.md §conversation-response`` 에 정의된
컨트랙트와 ``_handle_conversation_message`` → ``_finalize_if_complete`` 연결을
동시에 검증한다.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from app.services import conversation_service as svc


class _FakeRedis:
    """Minimal async Redis stand-in."""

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


def _bootstrap_job(fake_redis: _FakeRedis, session_id: int = 100) -> str:
    """세션 + analyze job 생성 후 job_id 반환."""
    session_data = json.dumps({"sessionId": session_id, "messages": []})
    fake_redis.store[f"{svc._SESSION_KEY_PREFIX}{session_id}"] = session_data
    job_id = _run(svc.create_analyze_job(session_id, "별이 예뻐요."))
    return job_id


def _minimal_speech_result() -> dict:
    return {
        "wordResults": [
            {
                "original": "별",
                "standardPronunciation": "별",
                "userPronunciation": "벼",
                "isCorrect": False,
                "feedback": [],
            }
        ]
    }


# ---------- 케이스 1: drills 채워진 응답 ----------


def test_finalize_includes_drills_when_worker_provides_them(fake_redis: _FakeRedis) -> None:
    """conversation-worker가 drills 를 채워서 보냈을 때 finalResult 에 포함된다."""
    job_id = _bootstrap_job(fake_redis, session_id=101)

    drills_payload = [
        {"canonical": "ㄹ", "realized": "", "exampleWords": ["달", "물", "겨울"]},
        {"canonical": "ㄱ", "realized": "ㄲ", "exampleWords": ["가", "까"]},
    ]

    _run(svc.apply_conversation_result(
        job_id,
        {
            "contextEvaluation": {"score": 85, "grade": "좋음", "feedback": "자연스러워요!"},
            "nextQuestion": "어디 가세요?",
            "drills": drills_payload,
        },
    ))
    _run(svc.apply_speech_result(job_id, _minimal_speech_result()))

    result = _run(svc.get_analyze_result(job_id))

    assert result["status"] == "DONE"
    drills = result.get("drills")
    assert isinstance(drills, list), f"drills 는 리스트여야 한다, 실제: {type(drills)}"
    assert len(drills) == 2
    assert drills[0]["canonical"] == "ㄹ"
    assert drills[0]["realized"] == ""
    assert drills[0]["exampleWords"] == ["달", "물", "겨울"]
    assert drills[1]["canonical"] == "ㄱ"
    assert drills[1]["realized"] == "ㄲ"


# ---------- 케이스 2: drills 빈 리스트 ----------


def test_finalize_preserves_empty_drills_list(fake_redis: _FakeRedis) -> None:
    """conversation-worker 가 드릴 없이 빈 리스트를 보냈을 때 finalResult 에 [] 포함."""
    job_id = _bootstrap_job(fake_redis, session_id=102)

    _run(svc.apply_conversation_result(
        job_id,
        {
            "contextEvaluation": {"score": 70, "grade": "좋음", "feedback": "좋아요"},
            "nextQuestion": "또 해봐요.",
            "drills": [],
        },
    ))
    _run(svc.apply_speech_result(job_id, _minimal_speech_result()))

    result = _run(svc.get_analyze_result(job_id))

    assert result["status"] == "DONE"
    drills = result.get("drills")
    assert drills == [], f"빈 드릴 리스트가 유지돼야 한다, 실제: {drills}"


# ---------- 케이스 3: drills absent (legacy/mock 호환) ----------


def test_finalize_defaults_to_empty_drills_when_field_absent(fake_redis: _FakeRedis) -> None:
    """drills 키가 없는 legacy conversation-worker 응답 → finalResult 에 빈 리스트 기본값."""
    job_id = _bootstrap_job(fake_redis, session_id=103)

    _run(svc.apply_conversation_result(
        job_id,
        {
            "contextEvaluation": {"score": 90, "grade": "우수", "feedback": "훌륭!"},
            "nextQuestion": "다음 질문입니다.",
            # drills 키 absent — legacy mock-ai-worker 페이로드 모사.
        },
    ))
    _run(svc.apply_speech_result(job_id, _minimal_speech_result()))

    result = _run(svc.get_analyze_result(job_id))

    assert result["status"] == "DONE"
    drills = result.get("drills")
    assert drills == [], (
        f"drills absent → 빈 리스트 기본값이어야 한다 (legacy 호환), 실제: {drills}"
    )


# ---------- PENDING 상태에서 drills 미노출 ----------


def test_pending_result_does_not_include_drills(fake_redis: _FakeRedis) -> None:
    """아직 finalResult 없는 PENDING 상태에서는 drills 가 응답에 없어야 한다."""
    job_id = _bootstrap_job(fake_redis, session_id=104)

    # worker1 만 완료 — worker2 아직 pending.
    _run(svc.apply_conversation_result(
        job_id,
        {
            "contextEvaluation": {"score": 80, "grade": "좋음", "feedback": "ok"},
            "nextQuestion": "물어볼게요.",
            "drills": [{"canonical": "ㄹ", "realized": "", "exampleWords": []}],
        },
    ))

    result = _run(svc.get_analyze_result(job_id))

    assert result["status"] == "PENDING"
    # PENDING 응답에는 drills 포함되지 않음 — FE 가 DONE 폴링 결과만 소비.
    assert "drills" not in result
