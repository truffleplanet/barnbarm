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
import functools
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


def _load_recognizer(
    checkpoint: Path,
    vocab_path: Path,
    device: str,
    lm_path: Path | None,
):
    """Blocking load — runs in a thread executor so the event loop stays free.

    Isolated as a named function so the executor can pickle it safely and
    the lambda closure doesn't capture a mutable outer scope.
    """
    from bareun_asr import PhonemeRecognizer

    return PhonemeRecognizer.from_checkpoint(
        checkpoint_dir=checkpoint,
        vocab_path=vocab_path,
        device=device,
        lm_path=lm_path,
    )


def _warmup_recognizer(rec, *, n_samples: int = 16_000) -> int:
    """Run one dummy forward pass through the recognizer.

    First inference call after model load triggers JIT compilation,
    CUDA kernel autotune, and (on CPU) MKL-DNN buffer allocation; that
    cost can be 200–500 ms on top of the already non-trivial cold
    forward. By running a 1 s zero-signal forward at startup we shift
    that cost out of the first real request's latency budget. Isolated
    here so the executor pickles cleanly.
    """
    return rec.warmup(n_samples=n_samples)


async def get_recognizer():
    """Return (recognizer, vocab) — loading on first call."""
    global _recognizer, _vocab
    if _recognizer is not None:
        return _recognizer, _vocab

    async with _load_lock:
        if _recognizer is not None:
            return _recognizer, _vocab

        device = _resolve_device(settings.model_device)
        checkpoint = Path(settings.model_checkpoint_dir)
        vocab_path = Path(settings.model_vocab_path)

        if not checkpoint.exists():
            raise FileNotFoundError(
                f"MODEL_CHECKPOINT_DIR does not exist: {checkpoint}"
            )
        if not vocab_path.exists():
            raise FileNotFoundError(f"MODEL_VOCAB_PATH does not exist: {vocab_path}")

        lm_path = settings.decoder_lm_path  # Path | None
        if lm_path is not None and not lm_path.exists():
            logger.warning(
                "decoder_lm_path configured but file missing — falling back to greedy",
                extra={
                    "lm_path": str(lm_path),
                    "action": "fallback_greedy",
                },
            )
            lm_path = None

        logger.info(
            "Loading PhonemeRecognizer checkpoint=%s vocab=%s device=%s lm=%s",
            checkpoint,
            vocab_path,
            device,
            str(lm_path) if lm_path else "none",
        )
        # Loading is blocking I/O + torch init. Push it off the event loop
        # so the FastAPI health endpoint stays responsive during startup.
        loop = asyncio.get_running_loop()
        rec = await loop.run_in_executor(
            None,
            functools.partial(_load_recognizer, checkpoint, vocab_path, device, lm_path),
        )
        _recognizer = rec
        _vocab = rec.vocab
        logger.info(
            "PhonemeRecognizer ready (sample_rate=%d, lm_loaded=%s)",
            rec.sample_rate,
            rec.lm is not None,
        )

        # First forward-pass is materially slower than steady-state
        # (CUDA kernel autotune, MKL allocator priming, autograd
        # initialization). Pay that cost now so the first real Kafka
        # message doesn't see a ~200–500 ms penalty stacked on top of
        # normal inference. Failure here is logged but non-fatal — the
        # next real call will just absorb the cold-start hit instead.
        try:
            warmup_ms = await loop.run_in_executor(
                None,
                functools.partial(_warmup_recognizer, rec),
            )
            logger.info(
                "PhonemeRecognizer warmup forward complete (%d ms)",
                warmup_ms,
            )
        except Exception as exc:
            logger.warning(
                "PhonemeRecognizer warmup forward failed — non-fatal: %r",
                exc,
            )

        # 모델 로드 완료 → gauge 1로 설정
        from app.core.pipeline import _worker_model_loaded

        _worker_model_loaded.labels(model="wav2vec").set(1)

        return _recognizer, _vocab
