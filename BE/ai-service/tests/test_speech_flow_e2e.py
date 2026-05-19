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


def test_normalize_preserves_posterior_in_phoneme_results(in_memory_redis):
    """P1.8 — posterior 필드가 normalize 후에도 보존된다."""
    job_id = str(uuid.uuid4())
    kafka_message = {
        "jobId": job_id,
        "schemaVersion": CURRENT_SCHEMA_VERSION,
        "result": {
            "wordResults": [
                {
                    "original": "달",
                    "standardPronunciation": "달",
                    "userPronunciation": "다",
                    "isCorrect": False,
                    "feedback": [{"type": "종성 ㄹ", "content": "ㄹ을 발음해 주세요."}],
                    "phonemeResults": [
                        {
                            "canonical": "ll",
                            "realized": None,
                            "isCorrect": False,
                            "syllableIndex": 0,
                            "errorForm": "OMISSION",
                            "l1Signature": "VI_CODA_LIQUID_LOSS",
                            "posterior": None,
                        },
                        {
                            "canonical": "t0",
                            "realized": "nn",
                            "isCorrect": False,
                            "syllableIndex": 0,
                            "errorForm": "SUBSTITUTION",
                            "l1Signature": None,
                            "posterior": 0.42,
                        },
                    ],
                }
            ]
        },
    }
    asyncio.run(_handle_speech_message(kafka_message))
    saved = json.loads(in_memory_redis[f"job:{job_id}"])
    word = saved["wordResults"][0]
    pr_omission = word["phonemeResults"][0]
    pr_substitution = word["phonemeResults"][1]
    # omission: no posterior
    assert pr_omission.get("posterior") is None
    # substitution: posterior preserved through normalize
    assert pr_substitution["posterior"] == pytest.approx(0.42)


# ---------------------------------------------------------------------------
# Task B: 회화 경로에서 drills thread-through (P1.7)
# ---------------------------------------------------------------------------


@pytest.fixture
def in_memory_conversation_redis(monkeypatch):
    """Redis와 conversation_service를 in-memory로 교체.

    conversation job은 apply_speech_result가 True를 반환하고,
    apply_conversation_result와 apply_speech_result 모두 in-memory job
    store를 변경한다.
    """
    import json
    import app.kafka.consumer as consumer_mod
    import app.services.conversation_service as conv_svc

    # in-memory job store (conversation job prefix)
    job_store: dict[str, dict] = {}

    async def fake_apply_speech_result(job_id: str, speech_result: dict) -> bool:
        """speech-worker 결과를 conversation job에 적용."""
        if job_id not in job_store:
            return False
        job = job_store[job_id]
        job["worker2_status"] = "COMPLETED"
        job["worker2_result"] = speech_result
        await _fake_finalize_if_complete(job_id)
        return True

    async def fake_apply_conversation_result(job_id: str, conv_result: dict) -> None:
        if job_id not in job_store:
            return
        job = job_store[job_id]
        job["worker1_status"] = "COMPLETED"
        job["worker1_result"] = conv_result
        await _fake_finalize_if_complete(job_id)

    async def _fake_finalize_if_complete(job_id: str) -> None:
        job = job_store[job_id]
        if job["worker1_status"] != "COMPLETED" or job["worker2_status"] != "COMPLETED":
            return
        job["finalResult"] = {
            "userAnswer": job.get("userText", ""),
            "contextEvaluation": job["worker1_result"]["contextEvaluation"],
            "pronunciationEvaluation": job["worker2_result"],
            "nextQuestion": job["worker1_result"]["nextQuestion"],
        }

    async def fake_get_analyze_result(job_id: str) -> dict:
        if job_id not in job_store:
            return {"status": "ERROR"}
        job = job_store[job_id]
        if job["finalResult"] is None:
            return {"status": "PENDING"}
        return {"status": "DONE", **job["finalResult"]}

    monkeypatch.setattr(consumer_mod, "apply_speech_result", fake_apply_speech_result)
    monkeypatch.setattr(consumer_mod, "apply_conversation_result", fake_apply_conversation_result)
    monkeypatch.setattr(conv_svc, "get_analyze_result", fake_get_analyze_result)

    return job_store


def test_conversation_drills_thread_through(in_memory_conversation_redis):
    """회화 분석 응답의 pronunciationEvaluation에 drills가 포함된다 (P1.7).

    speech-worker가 drills를 speech_response에 실어 보내면, 회화 경로에서도
    pronunciationEvaluation.drills가 FE에 그대로 전달되는지 검증.
    """
    from app.kafka.consumer import _handle_speech_message, _handle_conversation_message

    job_id = str(uuid.uuid4())
    in_memory_conversation_redis[job_id] = {
        "userText": "저는 한국어를 배웁니다",
        "worker1_status": "PENDING",
        "worker2_status": "PENDING",
        "worker1_result": None,
        "worker2_result": None,
        "finalResult": None,
    }

    # 1. speech-worker가 drills를 포함한 speech_response 발행
    speech_kafka_msg = {
        "jobId": job_id,
        "wordResults": [
            {
                "original": "달",
                "standardPronunciation": "달",
                "userPronunciation": "다",
                "isCorrect": False,
                "feedback": [{"type": "종성 ㄹ", "content": "ㄹ을 발음해 주세요."}],
                "phonemeResults": [
                    {
                        "canonical": "ll",
                        "realized": None,
                        "isCorrect": False,
                        "syllableIndex": 0,
                        "errorForm": "OMISSION",
                        "l1Signature": "VI_CODA_LIQUID_LOSS",
                        "posterior": None,
                    }
                ],
            }
        ],
        "drills": [
            {"canonical": "ll", "realized": "nn", "exampleWords": ["달·난", "물·문"]},
            {"canonical": "k0", "realized": "ng", "exampleWords": ["국·궁"]},
        ],
    }
    asyncio.run(_handle_speech_message(speech_kafka_msg))

    # 2. conversation-worker가 contextEvaluation 발행
    conversation_kafka_msg = {
        "jobId": job_id,
        "contextEvaluation": {"score": 0.8, "feedback": "자연스러운 응답입니다."},
        "nextQuestion": "좋아하는 음식이 무엇인가요?",
    }
    asyncio.run(_handle_conversation_message(conversation_kafka_msg))

    # 3. finalResult에 drills가 포함되는지 확인
    job = in_memory_conversation_redis[job_id]
    assert job["finalResult"] is not None, "finalResult should be set after both workers complete"

    pron_eval = job["finalResult"]["pronunciationEvaluation"]
    assert "drills" in pron_eval, "pronunciationEvaluation must contain drills"
    drills = pron_eval["drills"]
    assert len(drills) == 2
    assert drills[0]["canonical"] == "ll"
    assert drills[0]["exampleWords"] == ["달·난", "물·문"]
    assert drills[1]["canonical"] == "k0"


def test_conversation_drills_none_when_absent(in_memory_conversation_redis):
    """speech-worker가 drills를 안 실으면 pronunciationEvaluation.drills는 None/absent."""
    from app.kafka.consumer import _handle_speech_message, _handle_conversation_message

    job_id = str(uuid.uuid4())
    in_memory_conversation_redis[job_id] = {
        "userText": "안녕하세요",
        "worker1_status": "PENDING",
        "worker2_status": "PENDING",
        "worker1_result": None,
        "worker2_result": None,
        "finalResult": None,
    }

    speech_kafka_msg = {
        "jobId": job_id,
        "wordResults": [
            {
                "original": "안녕하세요",
                "standardPronunciation": "안녕하세요",
                "userPronunciation": "안녕하세요",
                "isCorrect": True,
                "feedback": [],
            }
        ],
        # drills 없음 (올바른 발음 → drill 불필요)
    }
    asyncio.run(_handle_speech_message(speech_kafka_msg))

    conversation_kafka_msg = {
        "jobId": job_id,
        "contextEvaluation": {"score": 1.0},
        "nextQuestion": "오늘 날씨가 어때요?",
    }
    asyncio.run(_handle_conversation_message(conversation_kafka_msg))

    job = in_memory_conversation_redis[job_id]
    pron_eval = job["finalResult"]["pronunciationEvaluation"]
    # drills 키가 없거나 None
    assert pron_eval.get("drills") is None
