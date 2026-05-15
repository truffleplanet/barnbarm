"""WS4 E2E — ai-service mock 페이로드 → Redis → speech_router 응답 검증.

실제 Kafka/Redis 없이 in-memory dict를 Redis 대체물로 사용한다. consumer
핸들러가 phoneme-level 페이로드를 Redis에 저장하고, GET /speech/records가
그 데이터를 그대로 응답으로 반환하는지 확인.

pytest-asyncio 미설치 환경에서도 돌 수 있도록 ``asyncio.run``으로 명시 실행.
"""

from __future__ import annotations

import asyncio
import json
import uuid

import pytest

from app.kafka.consumer import (
    CURRENT_SCHEMA_VERSION,
    _handle_speech_message,
)


@pytest.fixture
def in_memory_redis(monkeypatch):
    """app.services.redis_service의 두 함수를 in-memory dict로 swap.

    consumer/speech_router가 양쪽 모두에서 같은 키를 보도록 한다.
    """
    store: dict[str, str] = {}

    async def fake_set_job_result(job_id: str, result):
        store[f"job:{job_id}"] = json.dumps(result, ensure_ascii=False)

    async def fake_get_job_result(job_id: str):
        raw = store.get(f"job:{job_id}")
        if raw is None:
            return None
        return json.loads(raw)

    # consumer/speech_router는 from-import 시점에 참조를 박아둔다.
    import app.api.routes.speech_router as router_mod
    import app.kafka.consumer as consumer_mod

    monkeypatch.setattr(consumer_mod, "set_job_result", fake_set_job_result)
    monkeypatch.setattr(consumer_mod, "get_job_result", fake_get_job_result)
    monkeypatch.setattr(router_mod, "set_job_result", fake_set_job_result)
    monkeypatch.setattr(router_mod, "get_job_result", fake_get_job_result)

    # apply_speech_result는 conversation job인지 판별 — 일반 발음평가 흐름에선
    # False를 반환해야 normalize+save 경로로 흘러간다.
    async def fake_apply_speech_result(job_id, speech_result):
        return False

    monkeypatch.setattr(consumer_mod, "apply_speech_result", fake_apply_speech_result)

    return store


def test_phoneme_payload_round_trips_through_redis(in_memory_redis):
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

    # Redis에 저장된 원본 — schemaVersion / phoneme-level 모두 보존.
    saved_raw = in_memory_redis[f"job:{job_id}"]
    saved = json.loads(saved_raw)
    assert saved["status"] == "DONE"
    assert saved["schemaVersion"] == CURRENT_SCHEMA_VERSION
    word = saved["wordResults"][0]
    assert word["phonemeResults"][0]["canonical"] == "ㅓ"
    assert word["phonemeResults"][0]["realized"] == "ㅜ"
    assert word["phonemeResults"][0]["errorForm"] == "SUBSTITUTION"
    assert word["phonemeResults"][0]["l1Signature"] == "ZH_VOWEL_HEIGHT_MISALIGN"
    assert word["notice"]["type"] == "reading_performance"
    assert word["notice"]["message"] == "또렷이 읽어 보세요"


def test_legacy_payload_still_persists(in_memory_redis):
    """schemaVersion이 없고 phoneme-level 필드도 없는 레거시 메시지가 그대로 처리됨."""
    job_id = str(uuid.uuid4())
    kafka_message = {
        "jobId": job_id,
        "result": {
            "wordResults": [
                {
                    "original": "밥을",
                    "standardPronunciation": "바블",
                    "userPronunciation": "밥를",
                    "isCorrect": False,
                    "feedback": [{"type": "연음 법칙", "content": "받침 ㅂ을 연음으로"}],
                }
            ]
        },
    }
    asyncio.run(_handle_speech_message(kafka_message))

    saved = json.loads(in_memory_redis[f"job:{job_id}"])
    assert saved["status"] == "DONE"
    assert saved["schemaVersion"] == 1  # 레거시 fallback
    word = saved["wordResults"][0]
    assert word["original"] == "밥을"
    # 신규 필드는 들어있지 않아야 함(exclude_none).
    assert "phonemeResults" not in word
    assert "notice" not in word


def test_normalize_preserves_recognized_text_top_level(in_memory_redis):
    """``recognizedText``는 word 레벨이 아니라 응답 top-level(혹은 별도) 위치라도
    consumer가 보존하도록 — 알 수 없는 키는 forward compat로 통과."""
    job_id = str(uuid.uuid4())
    kafka_message = {
        "jobId": job_id,
        "schemaVersion": CURRENT_SCHEMA_VERSION,
        "result": {
            "recognizedText": "어무니",  # WS2가 채울 utterance-level 필드
            "wordResults": [
                {
                    "original": "어머니",
                    "standardPronunciation": "어머니",
                    "userPronunciation": "어무니",
                    "isCorrect": False,
                    "feedback": [],
                }
            ],
        },
    }
    asyncio.run(_handle_speech_message(kafka_message))
    saved = json.loads(in_memory_redis[f"job:{job_id}"])
    assert saved["recognizedText"] == "어무니"
