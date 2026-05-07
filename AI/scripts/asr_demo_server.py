"""Tiny FastAPI demo for comparing trained ASR checkpoints in a browser.

Goal: pick a checkpoint, record a phrase, see the predicted K-SAMPA phoneme
sequence. Useful for qualitative comparison while training continues on
GPU 3 — this server runs CPU-only by default.

The actual inference logic lives in ``bareun_asr.PhonemeRecognizer`` and
is shared with the CLI (``python -m bareun_asr.infer``) and BE/ai-service.
This module is just an HTTP shell + a static checkpoint registry.

Run::

    cd /home/j-k14a302/S14P31A302/AI
    uv sync --extra asr-demo                                  # one time
    uv run python scripts/asr_demo_server.py

Then open http://localhost:8500/. With VS Code Remote-SSH the port is
auto-forwarded; otherwise use ``ssh -L 8500:localhost:8500 ...``.

Override device: ``ASR_DEMO_DEVICE=cuda:5 uv run python scripts/asr_demo_server.py``
(use only a free GPU; CUDA_VISIBLE_DEVICES=3 belongs to training).
"""

from __future__ import annotations

import io
import logging
import os
import time
from pathlib import Path
from typing import Any

import soundfile as sf
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from bareun_asr import PhonemeRecognizer
from bareun_common.audio import TARGET_SR

AI_ROOT = Path(__file__).resolve().parents[1]
VOCAB_PATH = AI_ROOT / "data/dataset_build/artifacts/combined/vocab.json"
STATIC_DIR = Path(__file__).resolve().parent / "asr_demo_static"
DEVICE = os.environ.get("ASR_DEMO_DEVICE", "cpu")

# Static registry. Append new checkpoints (Stage 4+) here once their runs finish.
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
        "label": "Stage 3 · balanced (zeroth ×2) · ep 5 · PER 4.63% ★ best",
        "path": AI_ROOT / "outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075",
    },
}

log = logging.getLogger("asr_demo")

# Lazy cache: PhonemeRecognizer per model_id. First request loads, rest reuse.
_recognizers: dict[str, PhonemeRecognizer] = {}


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
    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=path,
        vocab_path=VOCAB_PATH,
        device=DEVICE,
        normalize_mode="peak",
        model_id=model_id,
    )
    _recognizers[model_id] = rec
    log.info("loaded %s (vocab=%d)", model_id, len(rec.vocab))
    return rec


app = FastAPI(title="bareun-asr demo")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/models")
def list_models() -> list[dict[str, Any]]:
    return [
        {
            "id": mid,
            "label": meta["label"],
            "loaded": mid in _recognizers,
            "available": meta["path"].exists(),
        }
        for mid, meta in MODELS.items()
    ]


@app.post("/api/predict")
async def predict(
    model_id: str = Form(...),
    audio: UploadFile = File(...),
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
    t0 = time.time()
    result = rec.transcribe(audio_arr, sample_rate=sr)
    inference_ms = int((time.time() - t0) * 1000)

    return {
        "model_id": model_id,
        "phonemes": " ".join(result.phoneme_tokens),
        "n_phonemes": len(result.phoneme_tokens),
        "duration_sec": float(len(audio_arr) / TARGET_SR),
        "inference_ms": inference_ms,
        "device": DEVICE,
        "timestamps": [t.model_dump() for t in result.timestamps],
        "vocab_version": result.vocab_version,
    }


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8500, log_level="info")
