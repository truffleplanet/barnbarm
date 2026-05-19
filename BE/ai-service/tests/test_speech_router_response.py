"""WS4 — GET /speech/records/{job_id} 응답이 phoneme-level 필드를 노출하는지."""

from __future__ import annotations

import asyncio
import json
import uuid

import pytest

from app.kafka.consumer import CURRENT_SCHEMA_VERSION, _handle_speech_message


@pytest.fixture
def in_memory_redis(monkeypatch):
    store: dict[str, str] = {}

    async def fake_set_job_result(job_id: str, result):
        store[f"job:{job_id}"] = json.dumps(result, ensure_ascii=False)

    async def fake_get_job_result(job_id: str):
        raw = store.get(f"job:{job_id}")
        if raw is None:
            return None
        return json.loads(raw)

    import app.api.routes.speech_router as router_mod
    import app.kafka.consumer as consumer_mod

    monkeypatch.setattr(consumer_mod, "set_job_result", fake_set_job_result)
    monkeypatch.setattr(consumer_mod, "get_job_result", fake_get_job_result)
    monkeypatch.setattr(router_mod, "set_job_result", fake_set_job_result)
    monkeypatch.setattr(router_mod, "get_job_result", fake_get_job_result)

    async def fake_apply_speech_result(job_id, speech_result):
        return False

    monkeypatch.setattr(consumer_mod, "apply_speech_result", fake_apply_speech_result)
    return store


def test_get_record_exposes_phoneme_results(in_memory_redis):
    from app.api.routes.speech_router import get_record

    job_id = str(uuid.uuid4())
    kafka_message = {
        "jobId": job_id,
        "schemaVersion": CURRENT_SCHEMA_VERSION,
        "result": {
            "wordResults": [
                {
                    "original": "어머니",
                    "standardPronunciation": "어머니",
                    "userPronunciation": "어무니",
                    "isCorrect": False,
                    "feedback": [{"type": "DISTORTION", "content": "두 번째 음절을 또렷이"}],
                    "phonemeResults": [
                        {
                            "canonical": "ㅓ",
                            "realized": "ㅜ",
                            "isCorrect": False,
                            "syllableIndex": 1,
                            "errorForm": "SUBSTITUTION",
                            "l1Signature": "ZH_VOWEL_HEIGHT_MISALIGN",
                        }
                    ],
                    "notice": {"type": "reading_performance", "message": "또렷이 읽어 보세요"},
                }
            ]
        },
    }
    asyncio.run(_handle_speech_message(kafka_message))

    response = asyncio.run(get_record(job_id))
    # SuccessResponse 형식에서 result 추출 — ApiResponse.ok가 result 필드를 채움.
    # drills 활성화 이후 result는 { wordResults, drills } wrapper 객체.
    payload = response.result  # type: ignore[attr-defined]
    assert isinstance(payload, dict)
    assert "wordResults" in payload
    word_results = payload["wordResults"]
    assert len(word_results) == 1
    word = word_results[0]
    # exclude_none=True로 직렬화 — keys 존재 확인.
    assert word["phonemeResults"][0]["canonical"] == "ㅓ"
    assert word["phonemeResults"][0]["realized"] == "ㅜ"
    assert word["phonemeResults"][0]["errorForm"] == "SUBSTITUTION"
    assert word["phonemeResults"][0]["l1Signature"] == "ZH_VOWEL_HEIGHT_MISALIGN"
    assert word["notice"]["type"] == "reading_performance"
    assert word["notice"]["message"] == "또렷이 읽어 보세요"


def test_get_record_legacy_payload_no_phoneme_fields(in_memory_redis):
    """레거시 페이로드는 신규 필드 없이 응답 — 기존 클라이언트 호환성."""
    from app.api.routes.speech_router import get_record

    job_id = str(uuid.uuid4())
    kafka_message = {
        "jobId": job_id,
        "result": {
            "wordResults": [
                {
                    "original": "밥을",
                    "standardPronunciation": "바블",
                    "userPronunciation": "바블",
                    "isCorrect": True,
                    "feedback": [],
                }
            ]
        },
    }
    asyncio.run(_handle_speech_message(kafka_message))

    response = asyncio.run(get_record(job_id))
    payload = response.result  # type: ignore[attr-defined]
    assert isinstance(payload, dict)
    word_results = payload["wordResults"]
    word = word_results[0]
    assert "phonemeResults" not in word
    assert "notice" not in word
    assert word["original"] == "밥을"
    assert word["isCorrect"] is True
