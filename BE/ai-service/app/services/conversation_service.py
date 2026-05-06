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
        "status": "PENDING",
        "sessionId": session_id,
        "userText": user_text,
        "speechResult": None,
        "conversationResult": None,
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
    if job["status"] != "DONE":
        return {
            "status": "PENDING",
            "pronunciationEvaluation": "COMPLETED" if job["speechResult"] is not None else "PENDING",
            "contextEvaluation": "COMPLETED" if job["conversationResult"] is not None else "PENDING",
        }
    return {
        "status": "DONE",
        "userAnswer": job["userText"],
        "contextEvaluation": job["conversationResult"]["contextEvaluation"],
        "pronunciationEvaluation": job["speechResult"],
        "nextQuestion": job["conversationResult"]["nextQuestion"],
    }


async def apply_speech_result(job_id: str, speech_result: dict) -> bool:
    """conversation job의 speech 결과를 업데이트한다. conversation job이면 True 반환."""
    redis = get_redis()
    raw = await redis.get(f"{_JOB_KEY_PREFIX}{job_id}")
    if raw is None:
        return False

    job = json.loads(raw)
    job["speechResult"] = speech_result

    if job["conversationResult"] is not None:
        job["status"] = "DONE"
        await _append_session_messages(
            job["sessionId"],
            job["userText"],
        )

    await _save_job(redis, job_id, job)
    return True


async def apply_conversation_result(job_id: str, conversation_result: dict) -> None:
    redis = get_redis()
    raw = await redis.get(f"{_JOB_KEY_PREFIX}{job_id}")
    if raw is None:
        return

    job = json.loads(raw)
    job["conversationResult"] = conversation_result

    if job["speechResult"] is not None:
        job["status"] = "DONE"
        await _append_session_messages(
            job["sessionId"],
            job["userText"],
        )

    await _save_job(redis, job_id, job)


async def _save_job(redis, job_id: str, job_data: dict) -> None:
    ttl = _JOB_DONE_TTL if job_data["status"] == "DONE" else _JOB_PENDING_TTL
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
