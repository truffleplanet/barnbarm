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

WS3 (Feedback Hybrid): after the adapter produces wordResults, we
attach per-word phonemeResults derived from the diagnosis output. The
diagnosis itself stays untouched (WS1's territory); we only project the
classification onto the word buckets so the downstream LLM augmentation
in ai-service has the context it needs without having to re-run
diagnosis.
"""

from __future__ import annotations

import asyncio
import base64
import io
import logging

import numpy as np

from app.adapters.feedback_adapter import to_word_results
from app.config.settings import settings
from app.core.models import (
    PhonemeResult,
    SpeechRequest,
    SpeechResponse,
    WordFeedback,
    WordPronunciationResult,
)
from app.core.recognizer import get_recognizer

logger = logging.getLogger(__name__)


_HANGUL_LO = 0xAC00
_HANGUL_HI = 0xD7A3


def _syllable_to_word_map(input_text: str) -> dict[int, int]:
    """Map canonical syllable index → word index for ``input_text``.

    Mirrors ``feedback_adapter._build_syllable_to_word`` so the
    phoneme-level bucketing here lines up with the existing word-level
    bucketing. Kept private to pipeline.py to avoid touching the adapter
    (which is WS1's territory).
    """
    if not input_text.split():
        return {}
    syl_to_word: dict[int, int] = {}
    syl_idx = 0
    word_idx = 0
    seen_text_in_word = False
    for ch in input_text:
        if ch.isspace():
            if seen_text_in_word:
                word_idx += 1
                seen_text_in_word = False
            continue
        if _HANGUL_LO <= ord(ch) <= _HANGUL_HI:
            syl_to_word[syl_idx] = word_idx
            syl_idx += 1
        seen_text_in_word = True
    return syl_to_word


def _phoneme_results_per_word(
    *,
    errors,
    n_words: int,
    syl_to_word: dict[int, int],
) -> list[list[PhonemeResult]]:
    """Bucket diagnosed errors into per-word PhonemeResult lists.

    Each entry exposes the canonical/realized K-SAMPA pair, the
    syllableIndex, and the classification tags (errorForm / l1Signature)
    that the LLM prompt needs.
    """
    buckets: list[list[PhonemeResult]] = [[] for _ in range(n_words)]
    for err in errors:
        syl = err.canonical_syllable_index
        if syl is None:
            continue
        word_idx = syl_to_word.get(syl)
        if word_idx is None or word_idx >= n_words:
            continue
        buckets[word_idx].append(
            PhonemeResult(
                canonical=err.op.canon or "",
                realized=err.op.realized,
                isCorrect=False,
                syllableIndex=syl,
                errorForm=err.tags.error_form.value if err.tags.error_form else None,
                l1Signature=(
                    err.tags.l1_signature.value if err.tags.l1_signature else None
                ),
            )
        )
    return buckets


def _enrich_feedback_with_context(
    *,
    feedback_items: list[WordFeedback],
    phoneme_results: list[PhonemeResult],
) -> list[WordFeedback]:
    """Copy phoneme-level classification fields onto matching WordFeedback
    entries. WS1's adapter only set type/content; WS3 augments each entry
    with the diagnostic context so ai-service can branch without
    re-running diagnosis.
    """
    if not feedback_items or not phoneme_results:
        return feedback_items
    out: list[WordFeedback] = []
    # Pair by position: the adapter zips errors→messages in order, so the
    # i-th feedback corresponds to the i-th surfaced error in this word.
    for i, fb in enumerate(feedback_items):
        diag = phoneme_results[i] if i < len(phoneme_results) else None
        if diag is None:
            out.append(fb)
            continue
        out.append(
            fb.model_copy(
                update={
                    "syllableIndex": diag.syllableIndex,
                    "errorForm": diag.errorForm,
                    "l1Signature": diag.l1Signature,
                    "canonical": diag.canonical or None,
                    "realized": diag.realized,
                    "source": fb.source or "rule",
                }
            )
        )
    return out


def _attach_diagnosis_to_word_results(
    *,
    word_results: list[WordPronunciationResult],
    input_text: str,
    surfaced_errors,
) -> list[WordPronunciationResult]:
    """Return new wordResults carrying phonemeResults + enriched feedback.

    ``surfaced_errors`` are the same errors the adapter zipped with
    feedback messages — usually the post-``_should_surface`` list. Pass
    through the adapter's exact filter to keep alignment.
    """
    syl_to_word = _syllable_to_word_map(input_text)
    per_word = _phoneme_results_per_word(
        errors=surfaced_errors,
        n_words=len(word_results),
        syl_to_word=syl_to_word,
    )
    enriched: list[WordPronunciationResult] = []
    for i, wr in enumerate(word_results):
        bucket = per_word[i] if i < len(per_word) else []
        new_feedback = _enrich_feedback_with_context(
            feedback_items=wr.feedback,
            phoneme_results=bucket,
        )
        enriched.append(
            wr.model_copy(
                update={
                    "feedback": new_feedback,
                    "phonemeResults": bucket or None,
                }
            )
        )
    return enriched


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

    # WS3: attach phonemeResults + diagnostic context to wordResults so
    # the downstream LLM augmentation in ai-service has classification
    # without re-running diagnosis. Mirror the adapter's surface filter
    # exactly so positions zip.
    from app.adapters.feedback_adapter import _should_surface

    surfaced = [
        err
        for err in enriched
        if _should_surface(err, settings.surface_policy)
    ]
    if not diag.skipped_reason:
        word_results = _attach_diagnosis_to_word_results(
            word_results=word_results,
            input_text=req.inputText,
            surfaced_errors=surfaced,
        )

    return SpeechResponse(jobId=req.jobId, wordResults=word_results)
