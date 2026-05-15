"""FastAPI demo bundling Bareun AI modules in one page.

Phase 1 (current): ASR + G2P. TTS and STT cards land in later phases —
the page is a card grid so each new module just needs a router and a
card without re-doing the frontend.

Each module reports per-instance resource cost: load time, model memory,
inference time + running average, and (ASR) per-call peak memory. CPU
memory comes from /proc/self/status (VmRSS), GPU memory from
``torch.cuda.memory_allocated``. Both are best-effort but useful for
side-by-side comparison of checkpoints / engines.

Run::

    cd /home/j-k14a302/S14P31A302/AI
    uv sync --extra ai-demo
    uv run python scripts/ai_demo_server.py

Then open http://localhost:8500/. With VS Code Remote-SSH the port is
auto-forwarded; otherwise use ``ssh -L 8500:localhost:8500 ...``.

Override device: ``AI_DEMO_DEVICE=cuda:5 uv run python scripts/ai_demo_server.py``
(use only a free GPU; CUDA_VISIBLE_DEVICES=3 belongs to training).
"""

from __future__ import annotations

import io
import logging
import os
import time
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
import torch
from bareun_asr import PhonemeRecognizer
from bareun_common.audio import TARGET_SR
from bareun_common.logging_util import get_logger
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

AI_ROOT = Path(__file__).resolve().parents[1]
VOCAB_PATH = AI_ROOT / "data/dataset_build/artifacts/combined/vocab.json"
STATIC_DIR = Path(__file__).resolve().parent / "demo_static"
DEVICE = os.environ.get("AI_DEMO_DEVICE", os.environ.get("ASR_DEMO_DEVICE", "cpu"))


# ---------------------------------------------------------------------------
# Resource measurement
# ---------------------------------------------------------------------------


def _process_rss_mb() -> float:
    """Current process RSS in MB. Linux: /proc/self/status VmRSS."""
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024  # KB → MB
    except OSError:
        pass
    import resource as _r

    return _r.getrusage(_r.RUSAGE_SELF).ru_maxrss / 1024


def _gpu_alloc_mb(device: str) -> float | None:
    """Bytes currently allocated by torch on ``device``. None for CPU."""
    if not device.startswith("cuda") or not torch.cuda.is_available():
        return None
    try:
        return torch.cuda.memory_allocated(device) / (1024 * 1024)
    except (RuntimeError, ValueError):
        return None


def _measure_model_mem_delta_mb(rss_before: float, gpu_before: float | None) -> float:
    """Estimate the memory cost of whatever just got loaded.

    GPU: exact (memory_allocated diff). CPU: VmRSS diff — affected by
    the allocator/torch caching but close enough for a side-by-side feel.
    """
    if DEVICE.startswith("cuda") and gpu_before is not None:
        gpu_after = _gpu_alloc_mb(DEVICE) or 0.0
        return max(gpu_after - gpu_before, 0.0)
    return max(_process_rss_mb() - rss_before, 0.0)


# ---------------------------------------------------------------------------
# Static checkpoint registry. Append new checkpoints here.
# ---------------------------------------------------------------------------

MODELS: dict[str, dict[str, Any]] = {
    "stage2_lr1e-4": {
        "label": "Stage 2 · LR=1e-4 · best epoch 4 · PER 5.76%",
        "path": AI_ROOT / "outputs/2026-05-06/12-32-13/checkpoints/checkpoint-29120",
    },
    "stage2_lr3e-5": {
        "label": "Stage 2 · LR=3e-5 · best epoch 5 · PER 6.47%",
        "path": AI_ROOT / "outputs/2026-05-06/16-20-17/checkpoints/checkpoint-36400",
    },
    "stage2_lr3e-4": {
        "label": "Stage 2 · LR=3e-4 · best epoch 5 · PER 6.71%",
        "path": AI_ROOT / "outputs/2026-05-06/19-26-41/checkpoints/checkpoint-36400",
    },
    "stage3_seoul_only": {
        "label": "Stage 3 · seoul-only · ep 5 · PER 13.66% (zeroth collapses)",
        "path": AI_ROOT / "outputs/2026-05-07/09-46-16/checkpoints/checkpoint-23720",
    },
    "stage3_balanced": {
        "label": "Stage 3 · balanced (zeroth ×2) · ep 5 · PER 4.63% ★ best",  # noqa: RUF001
        "path": AI_ROOT / "outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075",
    },
}

log = get_logger("ai_demo")

# Lazy cache + per-model lifetime stats.
_recognizers: dict[str, PhonemeRecognizer] = {}
_asr_stats: dict[str, dict[str, Any]] = {}

# G2P (g2pk2) is a single global instance — first call pays the mecab dict load.
_g2p_loaded = False
_g2p_stats: dict[str, Any] = {
    "load_ms": None,
    "model_mem_mb": None,
    "n_calls": 0,
    "total_inference_ms": 0,
    "last_inference_ms": None,
}


def _ensure_g2p_loaded() -> None:
    """Force g2pk2 + mecab dict construction and record load cost on first call."""
    global _g2p_loaded
    if _g2p_loaded:
        return
    import bareun_g2p

    log.info("loading g2pk2 + mecab on first /api/g2p request")
    rss_before = _process_rss_mb()
    t0 = time.time()
    bareun_g2p.g2pk_pronunciation("안녕")  # warmup: triggers lazy G2p() construction
    load_ms = int((time.time() - t0) * 1000)
    model_mem_mb = max(_process_rss_mb() - rss_before, 0.0)
    _g2p_stats["load_ms"] = load_ms
    _g2p_stats["model_mem_mb"] = round(model_mem_mb, 1)
    _g2p_loaded = True
    log.info("g2pk2 ready — load %dms, +%.0f MB", load_ms, model_mem_mb)


class G2pConvertRequest(BaseModel):
    text: str


# ---------------------------------------------------------------------------
# STT (faster-whisper) registry + state
# ---------------------------------------------------------------------------

STT_MODELS: dict[str, dict[str, str]] = {
    "whisper_large_v3_turbo": {
        "label": "Whisper large-v3-turbo (CT2) — 빠름, 한국어 OK ★ default",
        "hf_id": "deepdml/faster-whisper-large-v3-turbo-ct2",
    },
    "whisper_large_v3": {
        "label": "Whisper large-v3 (CT2) — 더 정확, 더 느림",
        "hf_id": "Systran/faster-whisper-large-v3",
    },
}

_whisper_models: dict[str, Any] = {}
_stt_stats: dict[str, dict[str, Any]] = {}

# Boilerplate / repetition outputs faster-whisper emits on silence or
# when a CTC-style loop slips past the compression-ratio threshold.
# Lifted from prototypes/conversation_stt/02_ws_server.py.
_HALLUCINATION_PHRASES = (
    "MBC 뉴스",
    "시청해 주셔서 감사합니다",
    "구독과 좋아요",
    "다음 영상에서",
)


def _looks_hallucinated(text: str) -> bool:
    if not text:
        return False
    s = text.replace(" ", "")
    if len(s) >= 8:
        for ch in set(s):
            if s.count(ch) / len(s) > 0.5:
                return True
        for n in range(2, 7):
            for i in range(len(s) - n):
                seg = s[i : i + n]
                if s.count(seg) >= 4:
                    return True
    return any(p in text for p in _HALLUCINATION_PHRASES)


def _stt_compute_type() -> str:
    # CPU: int8 keeps RAM ~1.5GB. GPU: float16 is the prototype default.
    return os.environ.get("STT_COMPUTE_TYPE", "float16" if DEVICE.startswith("cuda") else "int8")


def _get_whisper(model_id: str) -> Any:
    if model_id not in STT_MODELS:
        raise HTTPException(404, f"unknown stt model_id {model_id!r}")
    if model_id in _whisper_models:
        return _whisper_models[model_id]

    from faster_whisper import WhisperModel

    hf_id = STT_MODELS[model_id]["hf_id"]
    compute = _stt_compute_type()
    log.info("loading whisper %s (device=%s, compute=%s)", hf_id, DEVICE, compute)
    rss_before = _process_rss_mb()
    gpu_before = _gpu_alloc_mb(DEVICE)
    t0 = time.time()
    m = WhisperModel(hf_id, device=DEVICE, compute_type=compute)
    # warmup with 1s of silence so the first user request doesn't pay it.
    segs, _info = m.transcribe(np.zeros(TARGET_SR, dtype=np.float32), language="ko", beam_size=1)
    list(segs)
    load_ms = int((time.time() - t0) * 1000)
    model_mem_mb = _measure_model_mem_delta_mb(rss_before, gpu_before)

    _whisper_models[model_id] = m
    _stt_stats[model_id] = {
        "load_ms": load_ms,
        "model_mem_mb": round(model_mem_mb, 1),
        "compute_type": compute,
        "n_calls": 0,
        "total_inference_ms": 0,
    }
    log.info(
        "whisper %s ready — load %dms, +%.0f MB on %s",
        model_id,
        load_ms,
        model_mem_mb,
        DEVICE,
    )
    return m


def _get_recognizer(model_id: str) -> PhonemeRecognizer:
    if model_id not in MODELS:
        raise HTTPException(404, f"unknown model_id {model_id!r}")
    if model_id in _recognizers:
        return _recognizers[model_id]

    meta = MODELS[model_id]
    path = meta["path"]
    if not path.exists():
        raise HTTPException(503, f"checkpoint missing on disk: {path}")

    log.info("loading %s from %s on %s", model_id, path, DEVICE)
    rss_before = _process_rss_mb()
    gpu_before = _gpu_alloc_mb(DEVICE)
    t0 = time.time()
    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=path,
        vocab_path=VOCAB_PATH,
        device=DEVICE,
        normalize_mode="peak",
        model_id=model_id,
    )
    load_ms = int((time.time() - t0) * 1000)
    model_mem_mb = _measure_model_mem_delta_mb(rss_before, gpu_before)

    _recognizers[model_id] = rec
    _asr_stats[model_id] = {
        "load_ms": load_ms,
        "model_mem_mb": round(model_mem_mb, 1),
        "n_calls": 0,
        "total_inference_ms": 0,
        "last_peak_mem_mb": None,
    }
    log.info(
        "loaded %s (vocab=%d) — load %dms, +%.0f MB on %s",
        model_id,
        len(rec.vocab),
        load_ms,
        model_mem_mb,
        DEVICE,
    )
    return rec


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="bareun-ai demo")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/info")
def info() -> dict[str, Any]:
    """Server-wide state: device, total memory, which modules have models loaded."""
    return {
        "device": DEVICE,
        "process_rss_mb": round(_process_rss_mb(), 1),
        "gpu_allocated_mb": _gpu_alloc_mb(DEVICE),
        "modules": {
            "asr": {
                "n_loaded": len(_recognizers),
                "loaded_ids": sorted(_recognizers.keys()),
            },
            "g2p": {
                "loaded": _g2p_loaded,
                "n_calls": _g2p_stats["n_calls"],
                "model_mem_mb": _g2p_stats["model_mem_mb"],
            },
            "stt": {
                "n_loaded": len(_whisper_models),
                "loaded_ids": sorted(_whisper_models.keys()),
            },
            # TTS module will register here in a later phase.
        },
    }


@app.get("/api/asr/models")
def list_asr_models() -> list[dict[str, Any]]:
    out = []
    for mid, meta in MODELS.items():
        s = _asr_stats.get(mid)
        out.append(
            {
                "id": mid,
                "label": meta["label"],
                "loaded": mid in _recognizers,
                "available": meta["path"].exists(),
                "stats": (
                    None
                    if s is None
                    else {
                        "load_ms": s["load_ms"],
                        "model_mem_mb": s["model_mem_mb"],
                        "n_calls": s["n_calls"],
                        "avg_inference_ms": (
                            int(s["total_inference_ms"] / s["n_calls"]) if s["n_calls"] else None
                        ),
                        "last_peak_mem_mb": s["last_peak_mem_mb"],
                    }
                ),
            }
        )
    return out


@app.post("/api/asr/predict")
async def predict_asr(
    model_id: str = Form(...),
    audio: UploadFile = File(...),  # noqa: B008  (FastAPI DI idiom)
) -> dict[str, Any]:
    blob = await audio.read()
    try:
        audio_arr, sr = sf.read(io.BytesIO(blob), dtype="float32")
    except Exception as e:
        raise HTTPException(400, f"failed to decode audio: {e}") from e
    if audio_arr.ndim > 1:
        audio_arr = audio_arr.mean(axis=1)
    if sr != TARGET_SR:
        raise HTTPException(
            400,
            f"audio sample rate {sr} != {TARGET_SR}; client must resample to 16 kHz",
        )

    rec = _get_recognizer(model_id)

    # Reset GPU peak so each call's peak reflects only that call.
    if DEVICE.startswith("cuda") and torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats(DEVICE)
    gpu_before = _gpu_alloc_mb(DEVICE) or 0.0
    rss_before = _process_rss_mb()
    t0 = time.time()
    result = rec.transcribe(audio_arr, sample_rate=sr)
    inference_ms = int((time.time() - t0) * 1000)

    if DEVICE.startswith("cuda") and torch.cuda.is_available():
        peak_mb = torch.cuda.max_memory_allocated(DEVICE) / (1024 * 1024) - gpu_before
    else:
        # CPU peak isn't available cheaply; report RSS delta as a proxy.
        peak_mb = max(_process_rss_mb() - rss_before, 0.0)

    s = _asr_stats[model_id]
    s["n_calls"] += 1
    s["total_inference_ms"] += inference_ms
    s["last_peak_mem_mb"] = round(peak_mb, 1)

    return {
        "model_id": model_id,
        "phonemes": " ".join(result.phoneme_tokens),
        "n_phonemes": len(result.phoneme_tokens),
        "duration_sec": float(len(audio_arr) / TARGET_SR),
        "device": DEVICE,
        "timestamps": [t.model_dump() for t in result.timestamps],
        "vocab_version": result.vocab_version,
        "metrics": {
            "inference_ms": inference_ms,
            "avg_inference_ms": int(s["total_inference_ms"] / s["n_calls"]),
            "n_calls": s["n_calls"],
            "load_ms": s["load_ms"],
            "model_mem_mb": s["model_mem_mb"],
            "peak_mem_mb": round(peak_mb, 1),
        },
    }


# ---------------------------------------------------------------------------
# G2P routes
# ---------------------------------------------------------------------------


@app.get("/api/g2p/info")
def g2p_info() -> dict[str, Any]:
    s = _g2p_stats
    return {
        "loaded": _g2p_loaded,
        "load_ms": s["load_ms"],
        "model_mem_mb": s["model_mem_mb"],
        "n_calls": s["n_calls"],
        "avg_inference_ms": (int(s["total_inference_ms"] / s["n_calls"]) if s["n_calls"] else None),
        "last_inference_ms": s["last_inference_ms"],
    }


@app.post("/api/g2p/convert")
def convert_g2p(req: G2pConvertRequest) -> dict[str, Any]:
    text = req.text.strip()
    if not text:
        raise HTTPException(400, "text is required")
    _ensure_g2p_loaded()

    import bareun_g2p

    t0 = time.time()
    result = bareun_g2p.to_g2p_result(text)
    # Reuse the surface form g2pk2 already produced; same mapping the
    # ASR vocab was built from, so tokens line up 1:1 for comparison.
    k_sampa_tokens = bareun_g2p.hangul_to_ksampa(result.pronunciation)
    inference_ms = int((time.time() - t0) * 1000)

    s = _g2p_stats
    s["n_calls"] += 1
    s["total_inference_ms"] += inference_ms
    s["last_inference_ms"] = inference_ms

    return {
        "text": result.text,
        "pronunciation": result.pronunciation,
        "phoneme_seq": result.phoneme_seq,
        "k_sampa_seq": " ".join(k_sampa_tokens),
        "n_phonemes": len(k_sampa_tokens),
        "rule_traces": [t.model_dump() for t in result.rule_traces],
        "metrics": {
            "inference_ms": inference_ms,
            "avg_inference_ms": int(s["total_inference_ms"] / s["n_calls"]),
            "n_calls": s["n_calls"],
            "load_ms": s["load_ms"],
            "model_mem_mb": s["model_mem_mb"],
        },
    }


# ---------------------------------------------------------------------------
# STT routes
# ---------------------------------------------------------------------------


@app.get("/api/stt/models")
def list_stt_models() -> list[dict[str, Any]]:
    out = []
    for mid, meta in STT_MODELS.items():
        s = _stt_stats.get(mid)
        out.append(
            {
                "id": mid,
                "label": meta["label"],
                "hf_id": meta["hf_id"],
                "loaded": mid in _whisper_models,
                "stats": (
                    None
                    if s is None
                    else {
                        "load_ms": s["load_ms"],
                        "model_mem_mb": s["model_mem_mb"],
                        "compute_type": s["compute_type"],
                        "n_calls": s["n_calls"],
                        "avg_inference_ms": (
                            int(s["total_inference_ms"] / s["n_calls"]) if s["n_calls"] else None
                        ),
                    }
                ),
            }
        )
    return out


@app.post("/api/stt/transcribe")
async def transcribe_stt(
    model_id: str = Form(...),
    audio: UploadFile = File(...),  # noqa: B008  (FastAPI DI idiom)
) -> dict[str, Any]:
    blob = await audio.read()
    try:
        audio_arr, sr = sf.read(io.BytesIO(blob), dtype="float32")
    except Exception as e:
        raise HTTPException(400, f"failed to decode audio: {e}") from e
    if audio_arr.ndim > 1:
        audio_arr = audio_arr.mean(axis=1)
    if sr != TARGET_SR:
        raise HTTPException(
            400,
            f"audio sample rate {sr} != {TARGET_SR}; client must resample to 16 kHz",
        )

    m = _get_whisper(model_id)

    if DEVICE.startswith("cuda") and torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats(DEVICE)
    gpu_before = _gpu_alloc_mb(DEVICE) or 0.0
    rss_before = _process_rss_mb()
    t0 = time.time()
    segments, _info = m.transcribe(
        audio_arr,
        language="ko",
        beam_size=1,
        condition_on_previous_text=False,
        vad_filter=False,
        temperature=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
        compression_ratio_threshold=2.4,
        log_prob_threshold=-1.0,
        no_speech_threshold=0.6,
    )
    raw_text = "".join(seg.text for seg in segments).strip()
    inference_ms = int((time.time() - t0) * 1000)

    hallucinated = _looks_hallucinated(raw_text)
    text = "" if hallucinated else raw_text

    if DEVICE.startswith("cuda") and torch.cuda.is_available():
        peak_mb = torch.cuda.max_memory_allocated(DEVICE) / (1024 * 1024) - gpu_before
    else:
        peak_mb = max(_process_rss_mb() - rss_before, 0.0)

    s = _stt_stats[model_id]
    s["n_calls"] += 1
    s["total_inference_ms"] += inference_ms

    duration_sec = float(len(audio_arr) / TARGET_SR)
    rtf = inference_ms / (duration_sec * 1000) if duration_sec > 0 else None

    return {
        "model_id": model_id,
        "text": text,
        "raw_text": raw_text,
        "hallucinated": hallucinated,
        "duration_sec": duration_sec,
        "device": DEVICE,
        "metrics": {
            "inference_ms": inference_ms,
            "avg_inference_ms": int(s["total_inference_ms"] / s["n_calls"]),
            "n_calls": s["n_calls"],
            "load_ms": s["load_ms"],
            "model_mem_mb": s["model_mem_mb"],
            "compute_type": s["compute_type"],
            "peak_mem_mb": round(peak_mb, 1),
            "rtf": round(rtf, 3) if rtf is not None else None,
        },
    }


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8500, log_level="info")
