"""Transport-agnostic speech pipeline.

This is the single function every transport calls. Inputs and outputs are
plain Pydantic — no Kafka, no FastAPI types — so the same coroutine fits a
Kafka consumer, a FastAPI handler, or a RunPod Serverless handler without
any awareness of the wire format.

Reference implementation: ``AI/scripts/diagnose_e2e.py:diagnose_one``.
This module extracts that flow, drops the Whisper reading-gate (kept
optional, off by default — the gate is a separate model and not part of
the L1-only production path yet), and ends with the BE-contract adapter
instead of the rich FeedbackResult dump used by the audit CLI.
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging

import numpy as np

from app.adapters.feedback_adapter import to_word_results
from app.config.settings import settings
from app.core.models import SpeechRequest, SpeechResponse
from app.core.recognizer import get_recognizer

logger = logging.getLogger(__name__)


def _decode_audio(audio_b64: str, target_sr: int) -> tuple[np.ndarray, int]:
    """Decode the base64 audio payload into a float32 mono numpy array.

    Mirrors ``bareun_common.audio.load_wav`` semantics (raise on sr
    mismatch, downmix multi-channel) but reads from a BytesIO so we don't
    have to spill the upload to disk. soundfile auto-detects WAV/FLAC/etc.
    from the container header.
    """
    import soundfile as sf

    raw = base64.b64decode(audio_b64)
    buf = io.BytesIO(raw)
    audio, sr = sf.read(buf, dtype="float32")
    if sr != target_sr:
        raise ValueError(
            f"audio sample_rate={sr} does not match target_sr={target_sr}"
        )
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    return audio.astype(np.float32, copy=False), sr


def _resolve_l1(req: SpeechRequest):
    """Convert a string L1 (from request or settings default) to the enum.
    Returns None when no L1 is configured — caller will skip attach.
    """
    raw = req.l1 or settings.default_l1
    if not raw:
        return None
    from bareun_common.taxonomy import L1

    try:
        return L1(raw)
    except ValueError:
        logger.warning("unknown L1=%r, treating as no L1", raw)
        return None


async def process_speech_request(req: SpeechRequest) -> SpeechResponse:
    """Run G2P → ASR → scoring → feedback → adapter for one utterance."""
    rec, vocab = await get_recognizer()

    # Lazy imports keep the recognizer-less paths (unit tests) light.
    from bareun_feedback import attach_l1_signatures, build_feedback
    from bareun_g2p import hangul_to_ksampa, ksampa_to_hangul, to_g2p_result
    from bareun_scoring import diagnose_utterance

    g2p_out = to_g2p_result(req.inputText)
    canonical_phonemes = hangul_to_ksampa(g2p_out.pronunciation)

    audio, sr = _decode_audio(req.audio, target_sr=rec.sample_rate)
    # ASR is CPU/GPU-bound; push off the loop so concurrent Kafka messages
    # can interleave (loading is already executor'd in get_recognizer).
    loop = asyncio.get_running_loop()
    asr_out = await loop.run_in_executor(
        None, lambda: rec.transcribe_full(audio, sample_rate=sr)
    )

    # WS2: fill ASRResult.recognized_text with surface Hangul reconstructed
    # from the K-SAMPA phoneme tokens. Downstream (feedback_adapter) slices
    # this string per-word for the userPronunciation field. Empty when the
    # recognizer produced no tokens — the adapter falls back gracefully.
    asr_out.result.recognized_text = ksampa_to_hangul(
        asr_out.result.phoneme_tokens,
        asr_out.result.timestamps,
    )

    diag = diagnose_utterance(
        canonical_phonemes=canonical_phonemes,
        realized_phonemes=asr_out.result.phoneme_tokens,
        realized_timestamps=asr_out.result.timestamps,
        canonical_pronunciation=g2p_out.pronunciation,
        rule_traces=g2p_out.rule_traces,
        realized_posteriors=asr_out.result.phoneme_posteriors,
        logits=asr_out.logits,
        emission_frames=asr_out.emission_frames,
        vocab=vocab,
    )

    l1 = _resolve_l1(req)
    enriched = attach_l1_signatures(diag.errors, l1) if l1 else diag.errors

    feedback = build_feedback(
        errors=enriched,
        input_text=req.inputText,
        surface_policy=settings.surface_policy,
    )

    word_results = to_word_results(
        input_text=req.inputText,
        g2p=g2p_out,
        diagnosed=enriched,
        feedback=feedback,
        surface_policy=settings.surface_policy,
        skipped_reason=diag.skipped_reason,
    )

    return SpeechResponse(jobId=req.jobId, wordResults=word_results)
