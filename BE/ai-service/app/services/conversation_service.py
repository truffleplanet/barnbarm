import json
import uuid

from app.common.exceptions import AppException
from app.models.conversation import ConversationSessionResult
from app.services.redis_service import get_redis

_SESSION_TTL_SECONDS = 3600
_SESSION_KEY_PREFIX = "conversation:session:"
_SESSION_COUNTER_KEY = "conversation:session:counter"
_JOB_KEY_PREFIX = "conversation:job:"
_JOB_PENDING_TTL = 60
_JOB_DONE_TTL = 3600
_DUMMY_QUESTION = "{category} 상황입니다. 어떻게 말해야 할까요?"

_STATUS_PENDING = "PENDING"
_STATUS_COMPLETED = "COMPLETED"


async def create_conversation_session(category: str) -> ConversationSessionResult:
    redis = get_redis()
    session_id = await redis.incr(_SESSION_COUNTER_KEY)
    question = _DUMMY_QUESTION.format(category=category)
    session_data = {
        "sessionId": session_id,
        "category": category,
        "messages": [
            {"role": "assistant", "content": question},
        ],
    }
    await redis.set(
        f"{_SESSION_KEY_PREFIX}{session_id}",
        json.dumps(session_data, ensure_ascii=False),
        ex=_SESSION_TTL_SECONDS,
    )
    return ConversationSessionResult(sessionId=session_id, question=question)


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
    job["finalResult"] = {
        "userAnswer": job["userText"],
        "contextEvaluation": job["worker1_result"]["contextEvaluation"],
        "pronunciationEvaluation": job["worker2_result"],
        "nextQuestion": job["worker1_result"]["nextQuestion"],
    }
    await _append_session_messages(job["sessionId"], job["userText"])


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
    """세션을 즉시 만료한다. 세션이 존재하면 True 반환."""
    redis = get_redis()
    deleted = await redis.delete(f"{_SESSION_KEY_PREFIX}{session_id}")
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
