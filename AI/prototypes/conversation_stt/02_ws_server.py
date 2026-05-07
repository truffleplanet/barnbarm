# /// script
# requires-python = ">=3.11,<3.12"
# dependencies = [
#   "faster-whisper>=1.0",
#   "silero-vad>=5.1",
#   "fastapi>=0.110",
#   "uvicorn[standard]>=0.27",
#   "numpy>=1.26",
#   "torch>=2.2",
# ]
# ///
"""
FastAPI WebSocket STT server. Browser sends 16kHz mono Float32 PCM, server runs
Silero VAD + faster-whisper and pushes partial/final transcripts.

Run:
  CUDA_VISIBLE_DEVICES=3 uv run AI/prototypes/conversation_stt/02_ws_server.py

Then port-forward (from your laptop):
  ssh -L 8765:localhost:8765 <gpu-host>
And open http://localhost:8765/ in a browser.

Modes (selected by client via ?mode=A or ?mode=B query param):
  A  -- VAD-endpoint only: emit `final` when speech ends. Simplest.
  B  -- Sliding partials:  emit `partial` every ~400ms while speaking +
                           `final` on VAD end. Real-time UX.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path

import numpy as np
import torch
from faster_whisper import WhisperModel
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from silero_vad import VADIterator, load_silero_vad

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("stt")

SAMPLE_RATE = 16000
VAD_WINDOW = 512
PARTIAL_INTERVAL_S = 0.4
MIN_TRANSCRIBE_S = 0.3
MAX_UTTERANCE_S = 25.0

# Default: official OpenAI Whisper large-v3-turbo (CT2 conversion).
# Upgrade for better quality (slower): STT_MODEL=Systran/faster-whisper-large-v3
MODEL_ID = os.environ.get("STT_MODEL", "deepdml/faster-whisper-large-v3-turbo-ct2")
DEVICE = os.environ.get("STT_DEVICE", "cuda")
COMPUTE_TYPE = os.environ.get("STT_COMPUTE_TYPE", "float16")

log.info("loading whisper: %s (device=%s, compute=%s)", MODEL_ID, DEVICE, COMPUTE_TYPE)
WHISPER = WhisperModel(MODEL_ID, device=DEVICE, compute_type=COMPUTE_TYPE)
VAD_MODEL = load_silero_vad()
log.info("models loaded; warming up whisper...")
_t0 = time.perf_counter()
_segs, _ = WHISPER.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), language="ko", beam_size=1)
list(_segs)
log.info("warmup done in %.2fs; ready", time.perf_counter() - _t0)

app = FastAPI()
HERE = Path(__file__).parent


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(HERE / "03_client.html")


_HALLUCINATION_PHRASES = (
    "MBC 뉴스",
    "시청해 주셔서 감사합니다",
    "구독과 좋아요",
    "다음 영상에서",
)


def _looks_hallucinated(text: str) -> bool:
    """Catch the two main faster-whisper failure modes.

    1) Token/phrase repetition that slips past compression_ratio_threshold.
    2) Boilerplate "thanks for watching"-style outputs Whisper emits on silence.
    """
    if not text:
        return False
    s = text.replace(" ", "")
    if len(s) >= 8:
        # any single char taking >50% of (despaced) length
        for ch in set(s):
            if s.count(ch) / len(s) > 0.5:
                return True
        # any 2- to 6-char substring repeated >=4x
        for n in range(2, 7):
            for i in range(0, len(s) - n):
                seg = s[i:i + n]
                if s.count(seg) >= 4:
                    return True
    for phrase in _HALLUCINATION_PHRASES:
        if phrase in text:
            return True
    return False


def _whisper_run(audio: np.ndarray) -> str:
    segments, _ = WHISPER.transcribe(
        audio,
        language="ko",
        beam_size=1,
        condition_on_previous_text=False,
        vad_filter=False,
        temperature=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
        compression_ratio_threshold=2.4,
        log_prob_threshold=-1.0,
        no_speech_threshold=0.6,
    )
    text = "".join(s.text for s in segments).strip()
    if _looks_hallucinated(text):
        log.info("dropping hallucinated output: %s", text[:80])
        return ""
    return text


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    mode = ws.query_params.get("mode", "B").upper()
    if mode not in ("A", "B"):
        mode = "B"
    await ws.accept()
    await ws.send_json({"type": "ready", "mode": mode, "model": MODEL_ID})

    buffer = np.empty(0, dtype=np.float32)
    vad_iter = VADIterator(
        VAD_MODEL,
        sampling_rate=SAMPLE_RATE,
        threshold=0.6,
        min_silence_duration_ms=500,
        speech_pad_ms=200,
    )
    vad_cursor = 0           # samples already fed to VAD
    committed = 0            # samples already emitted as final
    speech_start_idx: int | None = None
    last_partial_t = 0.0
    transcribe_lock = asyncio.Lock()

    async def transcribe_range(start: int, end: int) -> tuple[str, float]:
        audio = buffer[start:end].copy()
        if audio.size < int(MIN_TRANSCRIBE_S * SAMPLE_RATE):
            return "", 0.0
        t0 = time.perf_counter()
        text = await asyncio.to_thread(_whisper_run, audio)
        return text, (time.perf_counter() - t0) * 1000.0

    async def emit_partial(start: int, end: int) -> None:
        async with transcribe_lock:
            text, ms = await transcribe_range(start, end)
            if text:
                await ws.send_json({"type": "partial", "text": text, "infer_ms": round(ms, 1)})

    log.info("session start  mode=%s", mode)
    try:
        while True:
            data = await ws.receive_bytes()
            if not data:
                continue
            chunk = np.frombuffer(data, dtype=np.float32)
            if chunk.size == 0:
                continue
            buffer = np.concatenate([buffer, chunk])

            # Process VAD in 512-sample windows
            while vad_cursor + VAD_WINDOW <= len(buffer):
                window = buffer[vad_cursor:vad_cursor + VAD_WINDOW]
                event = vad_iter(torch.from_numpy(window))
                vad_cursor += VAD_WINDOW
                if not event:
                    continue
                if "start" in event:
                    speech_start_idx = max(committed, vad_cursor - VAD_WINDOW)
                    await ws.send_json({"type": "vad_start", "t": time.time()})
                elif "end" in event:
                    end_idx = vad_cursor
                    speech_start_idx = None
                    await ws.send_json({"type": "vad_end", "t": time.time()})
                    text, ms = await transcribe_range(committed, end_idx)
                    if text:
                        await ws.send_json({"type": "final", "text": text, "infer_ms": round(ms, 1)})
                    committed = end_idx

            # Mode B: emit partials while speaking
            if mode == "B" and speech_start_idx is not None:
                now = time.time()
                if (now - last_partial_t) >= PARTIAL_INTERVAL_S and not transcribe_lock.locked():
                    last_partial_t = now
                    asyncio.create_task(emit_partial(committed, len(buffer)))

            # Safety cutoff: if a single utterance grows too long, force-flush
            if speech_start_idx is not None:
                pending_s = (len(buffer) - committed) / SAMPLE_RATE
                if pending_s > MAX_UTTERANCE_S:
                    text, ms = await transcribe_range(committed, len(buffer))
                    if text:
                        await ws.send_json({
                            "type": "final",
                            "text": text,
                            "infer_ms": round(ms, 1),
                            "forced": True,
                        })
                    committed = len(buffer)
                    vad_iter.reset_states()
                    speech_start_idx = None

    except WebSocketDisconnect:
        log.info("session end (disconnect)")
    except Exception:
        log.exception("session error")
        try:
            await ws.close()
        except Exception:
            pass


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8765")),
        log_level="info",
    )
