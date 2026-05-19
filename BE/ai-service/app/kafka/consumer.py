import json
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from aiokafka import AIOKafkaConsumer
from pydantic import ValidationError

from app.common.logging import (
    bind_job_id,
    bind_request_id,
    clear_job_id,
    clear_request_id,
    get_logger,
)
from app.config.settings import settings
from app.models.speech import WordPronunciationResult
from app.services.conversation_service import apply_conversation_result, apply_speech_result
from app.services.redis_service import get_job_result, set_job_result

logger = get_logger(__name__)

# WS4 — schemaVersion 도입. 새 페이로드(phonemeResults/notice/recognized_text 등)는
# 2 이상. 페이로드에 schemaVersion이 없으면 1로 간주(레거시 호환).
CURRENT_SCHEMA_VERSION = 2
LEGACY_SCHEMA_VERSION = 1

# WS0 신규 필드 — _looks_like_v2_payload가 어떤 필드를 보고 v2로 판정했는지
# 진단 로그에 실어 보내기 위해 enum-style set으로 묶어 둔다.
_V2_DETECT_FIELDS_WORD = frozenset({"phonemeResults", "notice"})
# "drills" at the top-level signals a speech-worker response with drill pairs active.
_V2_DETECT_FIELDS_RESULT = frozenset({"recognizedText", "drills"})


async def consume_speech_responses() -> None:
    await _consume_topic(
        topic=settings.kafka_topics.speech_response,
        group_id="ai-service-speech-group",
        handler=_handle_speech_message,
        error_log="speech_response 처리 중 오류 발생",
    )


async def consume_conversation_responses() -> None:
    await _consume_topic(
        topic=settings.kafka_topics.conversation_response,
        group_id="ai-service-conversation-group",
        handler=_handle_conversation_message,
        error_log="conversation_response 처리 중 오류 발생",
    )


async def consume_whisper_responses() -> None:
    """Track Q (2026-05-19) — whisper-worker Kafka 전환 후 추가.

    ``whisper_response`` 토픽을 소비해 ``app.services.whisper_service`` 의
    in-memory cache (``deliver_response``) 로 페이로드를 흘려보낸다.
    transcribe() 의 polling 측은 jobId 키의 asyncio.Event 로 깨어남.
    """
    await _consume_topic(
        topic=settings.kafka_topics.whisper_response,
        group_id="ai-service-whisper-group",
        handler=_handle_whisper_message,
        error_log="whisper_response 처리 중 오류 발생",
    )


async def _consume_topic(
    *,
    topic: str,
    group_id: str,
    handler: Callable[[dict[str, Any]], Awaitable[None]],
    error_log: str,
) -> None:
    consumer = AIOKafkaConsumer(
        topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=group_id,
        auto_offset_reset="latest",
    )
    await consumer.start()
    logger.info(
        "kafka consumer started",
        extra={"topic": topic, "groupId": group_id},
    )
    try:
        async for msg in consumer:
            await _dispatch_message(msg=msg, topic=topic, handler=handler, error_log=error_log)
    finally:
        await consumer.stop()
        logger.info(
            "kafka consumer stopped",
            extra={"topic": topic, "groupId": group_id},
        )


async def _dispatch_message(
    *,
    msg,
    topic: str,
    handler: Callable[[dict[str, Any]], Awaitable[None]],
    error_log: str,
) -> None:
    """Parse payload, bind correlation ids, dispatch handler with timing."""
    try:
        data = json.loads(msg.value)
    except Exception:
        logger.exception(
            "kafka message json decode failed",
            extra={"topic": topic},
        )
        return

    rid_token, jid_token, request_id = _bind_correlation(data, topic=topic)
    started = time.perf_counter()
    status = "ok"
    try:
        await handler(data)
    except Exception:
        status = "error"
        logger.exception(error_log, extra={"topic": topic})
    finally:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0)
        logger.info(
            "kafka message processed",
            extra={
                "topic": topic,
                "elapsedMs": elapsed_ms,
                "status": status,
                "requestId": request_id,
            },
        )
        clear_job_id(jid_token)
        clear_request_id(rid_token)


def _bind_correlation(
    data: dict[str, Any], *, topic: str
) -> tuple[Any, Any, str | None]:
    """Bind requestId/jobId from the payload into contextvars.

    Returns the reset tokens and the canonical requestId (newly minted
    when the payload omitted one — also logged as WARN, see contracts §1).
    """
    job_id = data.get("jobId")
    raw_request_id = data.get("requestId")
    request_id = raw_request_id
    if not request_id:
        request_id = str(uuid.uuid4())
        logger.warning(
            "kafka payload missing requestId, minted new one",
            extra={"topic": topic, "jobId": job_id, "requestId": request_id},
        )
    rid_token = bind_request_id(request_id)
    jid_token = bind_job_id(str(job_id) if job_id is not None else None)
    return rid_token, jid_token, request_id


async def _handle_speech_message(data: dict[str, Any]) -> None:
    job_id = _get_job_id(data)
    if job_id is None:
        return

    schema_version = _resolve_schema_version(data)

    # "result" 키(실제 음성 서비스) 또는 "pronunciationEvaluation" 키(mock) 모두 지원
    speech_result = data.get("result") or data.get("pronunciationEvaluation")
    if speech_result is None:
        speech_result = {
            key: value
            for key, value in data.items()
            if key not in {"jobId", "schemaVersion", "requestId"}
        }

    if not speech_result:
        return

    is_conversation_job = await apply_speech_result(job_id, speech_result)
    if not is_conversation_job:
        existing = await get_job_result(job_id)
        if existing and existing.get("status") == "DONE":
            return
        # WS4 — wordResults만이 아니라 speech_result 전체를 보존한다. WS0이 추가한
        # 새 optional 필드(phonemeResults/notice 및 향후 recognized_text 등)가
        # 손실 없이 ai-service → FE로 흐르도록 한다.
        normalized = _normalize_speech_result(speech_result)
        normalized["status"] = "DONE"
        normalized["schemaVersion"] = schema_version
        await set_job_result(job_id, normalized)


def _resolve_schema_version(data: dict[str, Any]) -> int:
    """페이로드에서 schemaVersion을 결정.

    - 명시된 ``schemaVersion``이 있으면 그 값(미래 버전이어도 보존, 경고만).
    - 없고 페이로드에 phoneme-level 필드(WS0 신규)가 보이면 자동으로 2로 승격.
    - 그 외엔 레거시(=1).
    """
    raw = data.get("schemaVersion")
    if raw is None:
        detected = _v2_detected_fields(data)
        if detected:
            # auto-promote v1 → v2: speech-worker가 schemaVersion 키를 누락해도
            # WS0 신규 필드가 보이면 v2 로 다룬다. 어떤 필드가 트리거였는지를
            # 로그에 남겨 production migration 진척도를 추적할 수 있게 한다.
            logger.info(
                "auto-promoted schemaVersion v1 → v2",
                extra={
                    "jobId": data.get("jobId"),
                    "detectedFields": sorted(detected),
                    "from": LEGACY_SCHEMA_VERSION,
                    "to": CURRENT_SCHEMA_VERSION,
                },
            )
            return CURRENT_SCHEMA_VERSION
        return LEGACY_SCHEMA_VERSION
    try:
        version = int(raw)
    except (TypeError, ValueError):
        logger.warning(
            "invalid schemaVersion, falling back to legacy",
            extra={
                "jobId": data.get("jobId"),
                "received": str(raw),
                "fallback": LEGACY_SCHEMA_VERSION,
            },
        )
        return LEGACY_SCHEMA_VERSION
    if version > CURRENT_SCHEMA_VERSION:
        logger.warning(
            "schemaVersion newer than supported, preserving as-is",
            extra={
                "jobId": data.get("jobId"),
                "received": version,
                "supported": CURRENT_SCHEMA_VERSION,
            },
        )
    return version


def _v2_detected_fields(data: dict[str, Any]) -> set[str]:
    """Return the set of v2-only fields visible in the payload.

    Empty set ⇒ payload looks legacy. Non-empty set ⇒ auto-promote and
    log which fields drove the promotion. Splits the legacy
    ``_looks_like_v2_payload`` boolean into structured evidence so we
    can dashboard the migration curve.
    """
    speech_result = data.get("result") or data.get("pronunciationEvaluation") or data
    if not isinstance(speech_result, dict):
        return set()
    detected: set[str] = set()
    for field in _V2_DETECT_FIELDS_RESULT:
        if field in speech_result and speech_result[field] is not None:
            detected.add(field)
    word_results = speech_result.get("wordResults")
    if isinstance(word_results, list):
        for word in word_results:
            if not isinstance(word, dict):
                continue
            for field in _V2_DETECT_FIELDS_WORD:
                if word.get(field) is not None:
                    detected.add(field)
            if detected.issuperset(_V2_DETECT_FIELDS_WORD):
                break
    return detected


def _looks_like_v2_payload(data: dict[str, Any]) -> bool:
    """Compatibility shim for callers that want a boolean answer.

    Prefer :func:`_v2_detected_fields` — that one feeds structured logs.
    """
    return bool(_v2_detected_fields(data))


def _normalize_speech_result(speech_result: dict[str, Any]) -> dict[str, Any]:
    """Word 페이로드를 Pydantic 모델로 한 번 통과시켜 호환성 보장 후 dict로 환원."""
    word_results_raw = speech_result.get("wordResults", [])
    if not isinstance(word_results_raw, list):
        return dict(speech_result)

    normalized_words: list[dict[str, Any]] = []
    dropped = 0
    for raw in word_results_raw:
        if not isinstance(raw, dict):
            normalized_words.append(raw)
            continue
        try:
            model = WordPronunciationResult.model_validate(raw)
        except ValidationError as e:
            dropped += 1
            logger.warning(
                "wordResult validation failed, preserving raw payload",
                extra={"errorCount": len(e.errors())},
            )
            normalized_words.append(raw)
            continue
        dumped = model.model_dump(mode="json", exclude_none=True)
        for key, value in raw.items():
            dumped.setdefault(key, value)
        normalized_words.append(dumped)

    if dropped:
        logger.info(
            "wordResult normalize summary",
            extra={
                "total": len(word_results_raw),
                "dropped": dropped,
            },
        )

    out = dict(speech_result)
    out["wordResults"] = normalized_words
    return out


async def _handle_conversation_message(data: dict[str, Any]) -> None:
    job_id = _get_job_id(data)
    if job_id is None:
        return

    # drills is an optional list of DrillItem dicts; absent in legacy/mock
    # payloads — default to empty list so _finalize_if_complete always has a
    # typed value regardless of whether conversation-worker emits the field.
    drills = data.get("drills")
    if not isinstance(drills, list):
        drills = []

    conversation_result = {
        "contextEvaluation": data.get("contextEvaluation"),
        "nextQuestion": data.get("nextQuestion"),
        "drills": drills,
    }
    await apply_conversation_result(job_id, conversation_result)


def _get_job_id(data: dict[str, Any]) -> str | None:
    job_id = data.get("jobId")
    if job_id:
        return job_id

    logger.warning(
        "kafka message skipped — jobId missing",
        extra={"keys": sorted(data.keys())},
    )
    return None


async def _handle_whisper_message(data: dict[str, Any]) -> None:
    """``whisper_response`` 페이로드를 whisper_service 의 polling 캐시로 전달.

    Track Q (2026-05-19) — whisper-worker 가 Kafka 로 전환됨에 따라 추가.
    페이로드 모양은 ``bareun_common.WhisperResponse`` — text/error/duration/...
    """
    job_id = _get_job_id(data)
    if job_id is None:
        return

    # whisper_service 는 ai-service.app.services 경로에 살아 있어서
    # 순환 import 회피를 위해 함수 내부에서 lazy import.
    from app.services.whisper_service import deliver_response

    deliver_response(job_id, data)
