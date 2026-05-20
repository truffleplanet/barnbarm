import json
import uuid

from app.common.exceptions import AppException
from app.common.logging import get_logger
from app.services.redis_service import get_redis
from app.services.speech_service import augment_word_results

logger = get_logger(__name__)

_SESSION_TTL_SECONDS = 3600
_SESSION_KEY_PREFIX = "conversation:session:"
_JOB_KEY_PREFIX = "conversation:job:"
# sessionId별 직전 speech 분석 wordResults 캐시. conversation-worker가
# next_question 생성 시 학습자 발음 약점 컨텍스트로 사용한다. 매 turn 종료
# (= speech_result 도착)마다 덮어쓰기 — 가장 최근 turn 1건만 보관해 prompt
# 길이를 일정하게 유지한다. TTL은 세션 TTL과 동일하게 늘여 세션 끝나기 전엔
# 끊기지 않는다. 세션 삭제 시 같이 cleanup.
_WEAKNESS_KEY_PREFIX = "conversation:weaknesses:"
_WEAKNESS_TTL_SECONDS = _SESSION_TTL_SECONDS
_JOB_PENDING_TTL = 60
_JOB_DONE_TTL = 3600

_STATUS_PENDING = "PENDING"
_STATUS_COMPLETED = "COMPLETED"


async def get_conversation_session(session_id: int) -> dict | None:
    redis = get_redis()
    raw = await redis.get(f"{_SESSION_KEY_PREFIX}{session_id}")
    if raw is None:
        return None
    return json.loads(raw)


async def create_analyze_job(session_id: int, user_text: str) -> str:
    job_id = str(uuid.uuid4())
    job_data = {
        "sessionId": session_id,
        "userText": user_text,
        "worker1_status": _STATUS_PENDING,
        "worker2_status": _STATUS_PENDING,
        "worker1_result": None,
        "worker2_result": None,
        "finalResult": None,
    }
    await get_redis().set(
        f"{_JOB_KEY_PREFIX}{job_id}",
        json.dumps(job_data, ensure_ascii=False),
        ex=_JOB_PENDING_TTL,
    )
    return job_id


async def get_analyze_result(job_id: str) -> dict:
    raw = await get_redis().get(f"{_JOB_KEY_PREFIX}{job_id}")
    if raw is None:
        return {"status": "ERROR"}
    job = json.loads(raw)

    if job["finalResult"] is None:
        return {
            "status": "PENDING",
            "contextEvaluation": job["worker1_status"],
            "pronunciationEvaluation": job["worker2_status"],
        }

    return {"status": "DONE", **job["finalResult"]}


async def apply_conversation_result(job_id: str, conversation_result: dict) -> None:
    """worker1(conversation) 결과 적용."""
    redis = get_redis()
    raw = await redis.get(f"{_JOB_KEY_PREFIX}{job_id}")
    if raw is None:
        return

    job = json.loads(raw)
    job["worker1_status"] = _STATUS_COMPLETED
    job["worker1_result"] = conversation_result

    await _finalize_if_complete(job)
    await _save_job(redis, job_id, job)


async def apply_speech_result(job_id: str, speech_result: dict) -> bool:
    """worker2(speech) 결과 적용. conversation job이면 True 반환."""
    redis = get_redis()
    raw = await redis.get(f"{_JOB_KEY_PREFIX}{job_id}")
    if raw is None:
        return False

    job = json.loads(raw)
    job["worker2_status"] = _STATUS_COMPLETED
    job["worker2_result"] = speech_result

    await _finalize_if_complete(job)
    await _save_job(redis, job_id, job)
    return True


async def _finalize_if_complete(job: dict) -> None:
    if job["worker1_status"] != _STATUS_COMPLETED or job["worker2_status"] != _STATUS_COMPLETED:
        return
    # drills comes from the conversation-worker result (worker1). It is an
    # explicit list[DrillItem]-compatible dict list, defaulting to [] when the
    # worker omitted the field (legacy / mock path).
    drills = job["worker1_result"].get("drills") or []

    # Apply the same LLM augmentation used in the speech (발음 검색) path so
    # conversation pronunciationEvaluation.wordResults are equally polished.
    # ``user_text`` (= Whisper transcription) is the canonical reference text
    # for conversation — it plays the same role as ``inputText`` in speech mode.
    # Augmentation happens here, inside the Kafka consumer callback, so it has
    # ZERO impact on the latency of the /analyze HTTP response (which returns a
    # jobId immediately). The polled result (/analyze/{job_id}) reflects augmented
    # feedback, consistent with the GET /speech/records/{job_id} path.
    # If augmentation fails for any reason the raw rule-based feedback is
    # preserved (augment_word_results never raises; it logs and falls through).
    speech_result = dict(job["worker2_result"]) if job["worker2_result"] else {}
    raw_word_results = speech_result.get("wordResults") or []
    augmented_words = await augment_word_results(
        raw_word_results,
        input_text=job.get("userText"),
    )
    augmented_word_dicts = [
        w.model_dump(mode="json", exclude_none=True) for w in augmented_words
    ]
    augmented_speech_result = {**speech_result, "wordResults": augmented_word_dicts}

    job["finalResult"] = {
        "userAnswer": job["userText"],
        "contextEvaluation": job["worker1_result"]["contextEvaluation"],
        "pronunciationEvaluation": augmented_speech_result,
        "nextQuestion": job["worker1_result"]["nextQuestion"],
        "drills": drills,
    }
    await _append_session_messages(job["sessionId"], job["userText"])
    # 다음 turn 의 conversation_request 가 약점 컨텍스트를 prompt에 주입할 수
    # 있도록 wordResults 만 떼어내 별도 키에 보존. augmented 결과를 저장해야
    # conversation-worker가 LLM 보강된 피드백 기반으로 약점을 추출할 수 있다.
    # (전체 pronunciationEvaluation 을 저장하면 drills/notice 등
    # conversation-worker가 안 쓰는 필드까지 끌고 다니게 됨 — 페이로드 최소화.)
    await _store_latest_word_results(job["sessionId"], augmented_speech_result)


async def _save_job(redis, job_id: str, job_data: dict) -> None:
    ttl = _JOB_DONE_TTL if job_data["finalResult"] is not None else _JOB_PENDING_TTL
    await redis.set(
        f"{_JOB_KEY_PREFIX}{job_id}",
        json.dumps(job_data, ensure_ascii=False),
        ex=ttl,
    )


async def save_next_question(session_id: int, next_question: str) -> None:
    redis = get_redis()
    raw = await redis.get(f"{_SESSION_KEY_PREFIX}{session_id}")
    if raw is None:
        raise AppException(code="SESSION_NOT_FOUND", message="회화 세션을 찾을 수 없습니다.", status_code=404)
    session = json.loads(raw)
    session["messages"].append({"role": "assistant", "content": next_question})
    await redis.set(
        f"{_SESSION_KEY_PREFIX}{session_id}",
        json.dumps(session, ensure_ascii=False),
        ex=_SESSION_TTL_SECONDS,
    )


async def expire_conversation_session(session_id: int) -> bool:
    """세션을 즉시 만료한다. 세션이 존재하면 True 반환.

    weakness cache 도 함께 cleanup — 세션 종료 후 같은 sessionId 가 재발급되는
    일은 없지만 (counter increment), TTL 의존하지 않고 즉시 비워둔다.
    """
    redis = get_redis()
    deleted = await redis.delete(f"{_SESSION_KEY_PREFIX}{session_id}")
    await redis.delete(f"{_WEAKNESS_KEY_PREFIX}{session_id}")
    return deleted > 0


async def _append_session_messages(session_id: int, user_text: str) -> None:
    redis = get_redis()
    raw = await redis.get(f"{_SESSION_KEY_PREFIX}{session_id}")
    if raw is None:
        return
    session = json.loads(raw)
    session["messages"].append({"role": "user", "content": user_text})
    await redis.set(
        f"{_SESSION_KEY_PREFIX}{session_id}",
        json.dumps(session, ensure_ascii=False),
        ex=_SESSION_TTL_SECONDS,
    )


async def _store_latest_word_results(session_id: int, speech_result: dict) -> None:
    """직전 speech 분석의 wordResults 를 conversation-worker 가 다음 turn 에서
    쓰도록 별도 키에 캐시한다.

    speech_result 페이로드 shape 은 mock/real 양쪽 다 받아낸다:
      * 정상 — ``{"wordResults": [...]}``
      * mock — 동일하게 ``wordResults`` 키를 노출 (mock-ai-worker 가 그렇게 게시)
    둘 다 아니면 wordResults 가 없거나 list 가 아니므로 silent skip.

    저장 실패는 약점 주입을 막을 뿐 회화 흐름 자체에 영향이 없도록 silently
    삼킨다 (로그만 남김). Redis 장애 시 다음 turn 에서 priorWordResults 없는
    상태로 호출 → 기존 prompt 흐름으로 자연스럽게 폴백.
    """
    word_results = speech_result.get("wordResults") if isinstance(speech_result, dict) else None
    if not isinstance(word_results, list) or not word_results:
        return
    try:
        await get_redis().set(
            f"{_WEAKNESS_KEY_PREFIX}{session_id}",
            json.dumps(word_results, ensure_ascii=False),
            ex=_WEAKNESS_TTL_SECONDS,
        )
    except Exception:  # pragma: no cover — Redis 장애만 잡고 fall through
        logger.exception(
            "conversation.weakness_store_failed",
            extra={"sessionId": session_id, "wordCount": len(word_results)},
        )


async def get_session_word_results(session_id: int) -> list[dict] | None:
    """conversation_router 에서 conversation_request 게시 직전 호출.

    Redis 에 캐시된 wordResults 가 없거나 (= 세션 첫 답변) 디코드 실패면
    None — 회화 워커는 None 을 받아 약점 컨텍스트 없이 기존 흐름대로
    Prompt 를 빌드한다.
    """
    raw = await get_redis().get(f"{_WEAKNESS_KEY_PREFIX}{session_id}")
    if raw is None:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning(
            "conversation.weakness_cache_corrupt",
            extra={"sessionId": session_id},
        )
        return None
    if not isinstance(data, list):
        return None
    return data
