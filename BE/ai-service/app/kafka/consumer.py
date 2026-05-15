import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiokafka import AIOKafkaConsumer
from pydantic import ValidationError

from app.config.settings import settings
from app.models.speech import WordPronunciationResult
from app.services.conversation_service import apply_conversation_result, apply_speech_result
from app.services.redis_service import get_job_result, set_job_result

logger = logging.getLogger(__name__)

# WS4 — schemaVersion 도입. 새 페이로드(phonemeResults/notice/recognized_text 등)는
# 2 이상. 페이로드에 schemaVersion이 없으면 1로 간주(레거시 호환).
CURRENT_SCHEMA_VERSION = 2
LEGACY_SCHEMA_VERSION = 1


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
    try:
        async for msg in consumer:
            try:
                data = json.loads(msg.value)
                await handler(data)
            except Exception:
                logger.exception(error_log)
    finally:
        await consumer.stop()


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
            if key not in {"jobId", "schemaVersion"}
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
      이 휴리스틱 덕분에 speech-worker가 ``SpeechResponse`` 직렬화 시
      ``schemaVersion`` 키를 빠뜨려도 신규 필드는 손실 없이 흐른다.
    - 그 외엔 레거시(=1).
    """
    raw = data.get("schemaVersion")
    if raw is None:
        if _looks_like_v2_payload(data):
            return CURRENT_SCHEMA_VERSION
        return LEGACY_SCHEMA_VERSION
    try:
        version = int(raw)
    except (TypeError, ValueError):
        logger.warning(
            "jobId=%s: invalid schemaVersion=%r, falling back to legacy",
            data.get("jobId"),
            raw,
        )
        return LEGACY_SCHEMA_VERSION
    if version > CURRENT_SCHEMA_VERSION:
        logger.warning(
            "jobId=%s: schemaVersion=%d is newer than supported=%d — preserving as-is",
            data.get("jobId"),
            version,
            CURRENT_SCHEMA_VERSION,
        )
    return version


def _looks_like_v2_payload(data: dict[str, Any]) -> bool:
    """WS0 신규 필드(phonemeResults/notice/recognizedText)가 보이면 v2로 간주.

    speech-worker가 응답에 ``schemaVersion`` 키를 안 실어도 자동 인식하기 위함.
    """
    speech_result = data.get("result") or data.get("pronunciationEvaluation") or data
    if not isinstance(speech_result, dict):
        return False
    if "recognizedText" in speech_result:
        return True
    word_results = speech_result.get("wordResults")
    if not isinstance(word_results, list):
        return False
    for word in word_results:
        if not isinstance(word, dict):
            continue
        if word.get("phonemeResults") is not None or word.get("notice") is not None:
            return True
    return False


def _normalize_speech_result(speech_result: dict[str, Any]) -> dict[str, Any]:
    """Word 페이로드를 Pydantic 모델로 한 번 통과시켜 호환성 보장 후 dict로 환원.

    - 알려진 필드(phonemeResults/notice 등 WS0 신규 포함)는 그대로 보존.
    - 알 수 없는 필드는 model_dump가 떨궈낼 수 있으므로 원본 dict와 합쳐
      손실을 최소화한다(forward compat).
    - 검증 실패 시에는 원본 dict를 그대로 저장하여 데이터 손실을 피한다.
    """
    word_results_raw = speech_result.get("wordResults", [])
    if not isinstance(word_results_raw, list):
        # 형식이 망가졌으면 원본 그대로 저장 — 진단/로그가 남도록.
        return dict(speech_result)

    normalized_words: list[dict[str, Any]] = []
    for raw in word_results_raw:
        if not isinstance(raw, dict):
            normalized_words.append(raw)  # 그대로 보존(분석용)
            continue
        try:
            model = WordPronunciationResult.model_validate(raw)
        except ValidationError as e:
            logger.warning(
                "wordResult validation failed, preserving raw payload: %s", e
            )
            normalized_words.append(raw)
            continue
        # exclude_none=True: optional 필드가 None이면 키 자체를 빼서 FE/구버전 호환.
        dumped = model.model_dump(mode="json", exclude_none=True)
        # forward compat: Pydantic이 모르는 필드도 살려 보낸다.
        for key, value in raw.items():
            dumped.setdefault(key, value)
        normalized_words.append(dumped)

    out = dict(speech_result)
    out["wordResults"] = normalized_words
    return out


async def _handle_conversation_message(data: dict[str, Any]) -> None:
    job_id = _get_job_id(data)
    if job_id is None:
        return

    conversation_result = {
        "contextEvaluation": data.get("contextEvaluation"),
        "nextQuestion": data.get("nextQuestion"),
    }
    await apply_conversation_result(job_id, conversation_result)


def _get_job_id(data: dict[str, Any]) -> str | None:
    job_id = data.get("jobId")
    if job_id:
        return job_id

    logger.warning("Kafka message skipped because jobId is missing: %s", data)
    return None
