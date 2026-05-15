"""Singleton PhonemeRecognizer.

The wav2vec2 phoneme model is ~1.2GB on disk and ~2.2GB resident — loading
it per request is unacceptable. We lazy-initialize on first call and cache
behind an asyncio lock so simultaneous startup requests don't double-load.

Device resolution:
* ``MODEL_DEVICE=auto`` (default) → ``cuda`` if available, else ``cpu``.
* explicit ``cpu`` / ``cuda`` / ``cuda:0`` honored verbatim.

The recognizer is thread-safe enough for the asyncio single-threaded loop;
if we ever move to a multi-process worker, each process gets its own
singleton automatically.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from app.config.settings import settings

logger = logging.getLogger(__name__)


_recognizer = None
_vocab = None
_load_lock = asyncio.Lock()


def _resolve_device(name: str) -> str:
    if name != "auto":
        return name
    try:
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:  # torch import failure → CPU is the safe fallback
        return "cpu"


async def get_recognizer():
    """Return (recognizer, vocab) — loading on first call."""
    global _recognizer, _vocab
    if _recognizer is not None:
        return _recognizer, _vocab

    async with _load_lock:
        if _recognizer is not None:
            return _recognizer, _vocab

        from bareun_asr import PhonemeRecognizer

        device = _resolve_device(settings.model_device)
        checkpoint = Path(settings.model_checkpoint_dir)
        vocab_path = Path(settings.model_vocab_path)

        if not checkpoint.exists():
            raise FileNotFoundError(
                f"MODEL_CHECKPOINT_DIR does not exist: {checkpoint}"
            )
        if not vocab_path.exists():
            raise FileNotFoundError(f"MODEL_VOCAB_PATH does not exist: {vocab_path}")

        logger.info(
            "Loading PhonemeRecognizer checkpoint=%s vocab=%s device=%s",
            checkpoint,
            vocab_path,
            device,
        )
        # Loading is blocking I/O + torch init. Push it off the event loop
        # so the FastAPI health endpoint stays responsive during startup.
        loop = asyncio.get_running_loop()
        rec = await loop.run_in_executor(
            None,
            lambda: PhonemeRecognizer.from_checkpoint(
                checkpoint_dir=checkpoint,
                vocab_path=vocab_path,
                device=device,
            ),
        )
        _recognizer = rec
        _vocab = rec.vocab
        logger.info("PhonemeRecognizer ready (sample_rate=%d)", rec.sample_rate)

        # 모델 로드 완료 → gauge 1로 설정
        from app.core.pipeline import _worker_model_loaded

        _worker_model_loaded.labels(model="wav2vec").set(1)

        return _recognizer, _vocab
