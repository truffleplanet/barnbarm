"""HTTP + WebSocket transcribe endpoints.

API 모양:

POST ``/v1/transcribe``  (multipart/form-data: audio + 선택적 metadata)
    응답: ``{"text": str, "language": str, "duration": float, "segments": list?}``.
    OpenAI Whisper 공식 ``/v1/audio/transcriptions`` 와 호환되도록 필드 정렬.

WebSocket ``/v1/transcribe-ws``
    클라이언트가 audio chunk (binary frame, WAV bytes 또는 raw PCM16) 를
    스트리밍으로 보내고 utterance 가 끝나면 텍스트 메시지 ``{"type":"end"}`` 로
    종료. 서버는 누적 audio 를 한 번 transcribe 한 뒤 ``{"type":"transcript",
    "text": ...}`` 로 반환.

  본격적 streaming whisper (partial transcripts every N seconds) 는 추후
  추가. 현재는 회화 분석 시나리오에서 utterance 가 짧고 (≤30s) latency 가
  ~0.3s 라 batch 한 번이면 충분.
"""

from __future__ import annotations

import asyncio
import io
import json
import time
from typing import Any

from fastapi import (
    APIRouter,
    File,
    Form,
    HTTPException,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from prometheus_client import Counter, Histogram

from app.common.logging import bind_request_id, clear_request_id, get_logger
from app.config.settings import settings
from app.core.whisper_service import (
    TranscriptionResult,
    transcribe_array,
    transcribe_bytes,
)

logger = get_logger(__name__)

_LATENCY_BUCKETS = (0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 13.0, 21.0)
_RTF_BUCKETS = (0.05, 0.1, 0.15, 0.25, 0.4, 0.6, 1.0, 1.5, 2.5, 4.0, 8.0)

_request_count = Counter(
    "whisper_worker_requests_total",
    "Number of transcribe requests by transport and status.",
    labelnames=("transport", "status"),
)
_latency_seconds = Histogram(
    "whisper_worker_latency_seconds",
    "Wall-clock latency of transcribe.",
    labelnames=("transport",),
    buckets=_LATENCY_BUCKETS,
)
_rtf = Histogram(
    "whisper_worker_realtime_factor",
    "Latency / audio duration.",
    labelnames=("transport",),
    buckets=_RTF_BUCKETS,
)


router = APIRouter(prefix="/v1", tags=["transcribe"])


def _result_to_payload(result: TranscriptionResult) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "text": result.text,
        "language": result.language,
        "duration": result.duration_seconds,
        "model": result.model_id,
    }
    if result.segments is not None:
        payload["segments"] = result.segments
    return payload


@router.post("/transcribe", summary="Batch transcribe (multipart audio)")
async def post_transcribe(
    audio: UploadFile = File(..., description="WAV/FLAC/OGG/MP3 audio file"),
    language: str | None = Form(default=None),
    beam_size: int | None = Form(default=None),
    return_segments: bool = Form(default=False),
    request_id: str | None = Form(default=None),
) -> dict[str, Any]:
    rid_token = bind_request_id(request_id)
    started = time.perf_counter()
    transport = "http"
    try:
        data = await audio.read()
        if not data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="empty audio body",
            )

        try:
            result = await transcribe_bytes(
                data,
                language=language,
                beam_size=beam_size,
                return_segments=return_segments,
            )
        except ValueError as exc:
            _request_count.labels(transport=transport, status="invalid").inc()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc

        elapsed = time.perf_counter() - started
        _latency_seconds.labels(transport=transport).observe(elapsed)
        if result.duration_seconds > 0:
            _rtf.labels(transport=transport).observe(elapsed / result.duration_seconds)
        _request_count.labels(transport=transport, status="ok").inc()
        logger.info(
            "transcribe.done",
            extra={
                "transport": transport,
                "audioBytes": len(data),
                "audioSeconds": round(result.duration_seconds, 4),
                "elapsedSeconds": round(elapsed, 4),
                "chars": len(result.text),
            },
        )
        return _result_to_payload(result)
    except HTTPException:
        raise
    except Exception:
        _request_count.labels(transport=transport, status="error").inc()
        logger.exception("transcribe.failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="transcribe failed",
        )
    finally:
        clear_request_id(rid_token)


@router.websocket("/transcribe-ws")
async def ws_transcribe(websocket: WebSocket) -> None:
    """WebSocket streaming transcribe.

    Protocol (intentionally simple — server reassembles full audio,
    transcribes once at end-of-utterance):

    1. Client connects, optionally sends a text frame with JSON config
       ``{"language": "ko", "beamSize": 1, "requestId": "..."}`` (all
       optional). The first non-JSON / binary frame switches the server
       into receive mode.
    2. Client streams binary frames containing audio bytes (WAV preferred
       — we only decode once at the end; raw PCM16 also accepted if the
       very first chunk has a WAV header).
    3. Client signals end with a text frame ``{"type":"end"}`` *or* by
       closing the connection. Server transcribes the accumulated buffer
       and responds with ``{"type":"transcript", "text": "...", ...}``.
    4. Server closes the connection.
    """
    await websocket.accept()

    transport = "ws"
    started = time.perf_counter()
    chunks: list[bytes] = []
    config: dict[str, Any] = {}
    request_id: str | None = None
    rid_token = None

    try:
        # 첫 프레임이 JSON config 인지 audio chunk 인지 구분.
        try:
            first = await asyncio.wait_for(
                websocket.receive(), timeout=settings.ws_first_chunk_timeout_s
            )
        except asyncio.TimeoutError:
            await websocket.close(code=1011, reason="no audio received")
            return

        if "text" in first and first["text"] is not None:
            try:
                config = json.loads(first["text"])
                request_id = config.get("requestId")
                rid_token = bind_request_id(request_id)
            except json.JSONDecodeError:
                # 텍스트인데 JSON 이 아니면 그냥 무시 (회로 종료 신호 가능성).
                if first["text"].strip() == "":
                    pass
        elif "bytes" in first and first["bytes"]:
            chunks.append(first["bytes"])

        # Loop: 추가 audio chunk + 종료 신호 대기.
        max_bytes = int(
            settings.ws_max_audio_seconds
            * settings.target_sample_rate
            * 2  # int16 = 2 bytes
            * 1.5  # WAV header / extra margin
        )
        total = sum(len(c) for c in chunks)

        while True:
            msg = await websocket.receive()
            if "text" in msg and msg["text"] is not None:
                try:
                    decoded = json.loads(msg["text"])
                    if decoded.get("type") == "end":
                        break
                except json.JSONDecodeError:
                    pass
                # 알 수 없는 텍스트는 무시.
                continue
            if "bytes" in msg and msg["bytes"]:
                chunks.append(msg["bytes"])
                total += len(msg["bytes"])
                if total > max_bytes:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "code": "audio_too_long",
                            "message": (
                                f"audio exceeds {settings.ws_max_audio_seconds}s cap"
                            ),
                        }
                    )
                    await websocket.close(code=1009, reason="audio too long")
                    return

        audio_bytes = b"".join(chunks)
        if not audio_bytes:
            await websocket.send_json(
                {"type": "error", "code": "empty_audio", "message": "no audio received"}
            )
            await websocket.close(code=1011, reason="empty audio")
            return

        try:
            result = await transcribe_bytes(
                audio_bytes,
                language=config.get("language"),
                beam_size=config.get("beamSize") or config.get("beam_size"),
                return_segments=bool(config.get("returnSegments", False)),
            )
        except ValueError as exc:
            _request_count.labels(transport=transport, status="invalid").inc()
            await websocket.send_json(
                {"type": "error", "code": "invalid_audio", "message": str(exc)}
            )
            await websocket.close(code=1003, reason="invalid audio")
            return

        elapsed = time.perf_counter() - started
        _latency_seconds.labels(transport=transport).observe(elapsed)
        if result.duration_seconds > 0:
            _rtf.labels(transport=transport).observe(elapsed / result.duration_seconds)
        _request_count.labels(transport=transport, status="ok").inc()

        await websocket.send_json(
            {"type": "transcript", **_result_to_payload(result)}
        )
        await websocket.close()
        logger.info(
            "transcribe.ws.done",
            extra={
                "transport": transport,
                "audioBytes": len(audio_bytes),
                "audioSeconds": round(result.duration_seconds, 4),
                "elapsedSeconds": round(elapsed, 4),
                "chars": len(result.text),
            },
        )
    except WebSocketDisconnect:
        _request_count.labels(transport=transport, status="disconnect").inc()
        logger.info("transcribe.ws.disconnect")
    except Exception:
        _request_count.labels(transport=transport, status="error").inc()
        logger.exception("transcribe.ws.failed")
        try:
            await websocket.close(code=1011, reason="server error")
        except Exception:
            pass
    finally:
        if rid_token is not None:
            clear_request_id(rid_token)
