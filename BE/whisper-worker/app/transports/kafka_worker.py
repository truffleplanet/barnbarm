"""Kafka transport — consumes whisper_request, publishes whisper_response.

Track Q (2026-05-19): whisper-worker 가 HTTP/WS 에서 Kafka 로 영구 전환.
speech-worker 의 ``BE/speech-worker/app/transports/kafka_worker.py`` 와
구조 1:1 매핑 — 차이는 inner work 만:

* speech-worker → wav2vec2 phoneme 진단 → SpeechResponse
* whisper-worker → Whisper transcribe → WhisperResponse

audio 는 base64 inline (speech-worker 와 동일 wire pattern). 운영 broker
가 이미 large message 허용 중 (30s 미만 발화 ~1.3MB).

Concurrency: 각 메시지를 자체 task 로 처리 — 한 utterance 의 GPU 추론이
다른 consume 를 막지 않음. 모델 singleton 의 ``_load_lock`` 이 모델 로드
직렬화만 보장.

LS3: 메시지 핸들러 진입 시 ``requestId`` / ``jobId`` 를 contextvars 에
바인딩 → pipeline / model 로그가 자동으로 correlation 캐리. 응답 payload
도 ``requestId`` 를 echo 해서 ai-service polling 측이 rebind 가능.
"""

from __future__ import annotations

import asyncio
import base64
import json
import time
import uuid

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
from app.core import whisper_service
from app.kafka.producer import get_producer, publish, stop_producer

try:
    # Source of truth for the Kafka wire schema. Falls back to local-only
    # dict handling if bareun_common path-dep wasn't installed (defensive —
    # production image installs it via uv sync).
    from bareun_common import WhisperRequest, WhisperResponse  # type: ignore[import]

    _HAS_SCHEMAS = True
except Exception:  # pragma: no cover — defensive only
    WhisperRequest = None  # type: ignore[assignment]
    WhisperResponse = None  # type: ignore[assignment]
    _HAS_SCHEMAS = False

logger = get_logger(__name__)


def _decode_audio(payload: dict) -> bytes:
    """Pull the base64 ``audio`` field out of a request payload.

    Raises ``ValueError`` for malformed / missing fields so the caller can
    publish a structured error response instead of silently dropping work.
    """
    audio_b64 = payload.get("audio")
    if not audio_b64 or not isinstance(audio_b64, str):
        raise ValueError("missing or invalid 'audio' field (expected base64 str)")
    try:
        return base64.b64decode(audio_b64, validate=False)
    except Exception as exc:
        raise ValueError(f"base64 decode failed: {exc}") from exc


async def _handle_message(payload: dict) -> None:
    job_id = payload.get("jobId", "")
    raw_request_id = payload.get("requestId")
    request_id = raw_request_id or str(uuid.uuid4())
    if not raw_request_id:
        logger.warning(
            "whisper_request payload missing requestId, minted new one",
            extra={"jobId": job_id, "requestId": request_id},
        )

    rid_token = bind_request_id(request_id)
    jid_token = bind_job_id(str(job_id) if job_id else None)
    started = time.perf_counter()
    status = "ok"
    try:
        # 1) Validate the wire schema (defensive — drops malformed payloads
        #    before we waste GPU on them).
        if _HAS_SCHEMAS:
            try:
                req = WhisperRequest.model_validate(payload)  # type: ignore[union-attr]
            except ValidationError as e:
                status = "invalid"
                logger.warning(
                    "invalid whisper_request",
                    extra={"errorCount": len(e.errors())},
                )
                # Publish a structured error so the ai-service caller doesn't
                # hang on PENDING forever.
                await _publish_error(
                    job_id=str(job_id),
                    request_id=request_id,
                    error="invalid_request",
                )
                return
            language = req.language or settings.whisper_language
            beam_size = req.beamSize or settings.whisper_beam_size
            return_segments = bool(req.returnSegments)
        else:  # pragma: no cover — defensive only
            language = payload.get("language") or settings.whisper_language
            beam_size = payload.get("beamSize") or settings.whisper_beam_size
            return_segments = bool(payload.get("returnSegments", False))

        # 2) Decode audio.
        try:
            audio_bytes = _decode_audio(payload)
        except ValueError as exc:
            status = "invalid_audio"
            logger.warning("invalid audio payload", extra={"reason": str(exc)})
            await _publish_error(
                job_id=str(job_id),
                request_id=request_id,
                error=f"invalid_audio: {exc}",
            )
            return

        # 3) Run the model.
        try:
            result = await whisper_service.transcribe_bytes(
                audio_bytes,
                language=language,
                beam_size=beam_size,
                return_segments=return_segments,
            )
        except ValueError as exc:
            # Audio decode / shape errors inside whisper_service.
            status = "decode_error"
            logger.warning("whisper decode failed", extra={"reason": str(exc)})
            await _publish_error(
                job_id=str(job_id),
                request_id=request_id,
                error=f"decode_failed: {exc}",
            )
            return
        except Exception:
            status = "model_error"
            logger.exception("whisper transcribe failed")
            await _publish_error(
                job_id=str(job_id),
                request_id=request_id,
                error="model_error",
            )
            return

        # 4) Publish.
        response_payload: dict = {
            "jobId": str(job_id),
            "requestId": request_id,
            "text": result.text,
            "language": result.language,
            "duration": result.duration_seconds,
            "model": result.model_id,
        }
        if result.segments is not None:
            response_payload["segments"] = result.segments

        # If the bareun_common path-dep is installed, validate the outgoing
        # payload too so contract drift is caught immediately (not 6 weeks
        # later in a polling test).
        if _HAS_SCHEMAS:
            try:
                WhisperResponse.model_validate(response_payload)  # type: ignore[union-attr]
            except ValidationError as e:
                logger.warning(
                    "outbound whisper_response failed schema check (publishing anyway)",
                    extra={"errorCount": len(e.errors())},
                )

        await publish(settings.kafka_whisper_response_topic, response_payload)
    finally:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0)
        logger.info(
            "whisper_request handled",
            extra={"elapsedMs": elapsed_ms, "status": status},
        )
        clear_job_id(jid_token)
        clear_request_id(rid_token)


async def _publish_error(*, job_id: str, request_id: str, error: str) -> None:
    """Helper — publish a structured error response so ai-service polling
    doesn't hang on PENDING.

    ai-service consumer treats ``error`` non-None as a failure and surfaces
    503/STT_UNAVAILABLE to the caller.
    """
    payload = {
        "jobId": job_id,
        "requestId": request_id,
        "text": "",
        "language": settings.whisper_language,
        "duration": 0.0,
        "model": "",
        "error": error,
    }
    try:
        await publish(settings.kafka_whisper_response_topic, payload)
    except Exception:
        logger.exception("failed to publish whisper_response error payload")


async def run_kafka_worker() -> None:
    # Producer warms before consumer so the first published message doesn't
    # pay startup latency on top of inference latency.
    await get_producer()
    consumer = AIOKafkaConsumer(
        settings.kafka_whisper_request_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=f"{settings.kafka_group_id}-whisper",
        auto_offset_reset=settings.kafka_auto_offset_reset,
        enable_auto_commit=True,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )
    await consumer.start()
    pending: set[asyncio.Task] = set()
    logger.info(
        "whisper-worker kafka consumer started",
        extra={
            "topic": settings.kafka_whisper_request_topic,
            "groupId": f"{settings.kafka_group_id}-whisper",
            "bootstrap": settings.kafka_bootstrap_servers,
        },
    )
    try:
        async for msg in consumer:
            payload = msg.value
            job_id = payload.get("jobId")
            request_id = payload.get("requestId")
            logger.info(
                "whisper_request received",
                extra={
                    "jobId": job_id,
                    "requestId": request_id,
                    "topic": settings.kafka_whisper_request_topic,
                },
            )
            task = asyncio.create_task(_handle_message(payload))
            pending.add(task)
            task.add_done_callback(pending.discard)
    finally:
        for task in list(pending):
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        await consumer.stop()
        await stop_producer()
        logger.info("whisper-worker kafka consumer stopped")
