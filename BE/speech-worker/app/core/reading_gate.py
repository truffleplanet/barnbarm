"""Reading-performance pre-filter gate for the speech pipeline.

Wraps ``bareun_scoring.reading_performance.detect_reading_performance`` with:

* A lazy-loaded faster-whisper model (singleton, loaded once at first call).
* Graceful fallback: if faster-whisper is not installed, or if the model
  download fails, gate is disabled and the pipeline proceeds normally.
  This mirrors the LM-rescoring fallback in ``recognizer.py``.

Entry point: ``run_reading_gate(audio, input_text)``

Returns ``None`` when the gate is disabled or the utterance is a valid
attempt.  Returns a ``ReadingPerformanceNotice`` when the gate fires,
which the pipeline can use to short-circuit phoneme diagnosis.

Gate disablement conditions:
  * ``settings.reading_gate_enabled == False`` (default)
  * ``faster-whisper`` package not installed
  * Whisper model failed to load at first call (cached as permanently disabled)

Performance note:
  tiny model + beam=1 on CPU: ~1–2 s for a 5 s utterance (single-threaded
  CTranslate2).  The pipeline currently runs this synchronously in the same
  executor thread as ASR — acceptable for a pre-filter that short-circuits
  the heavier wav2vec2 path when it fires.  If interactive latency becomes
  an issue, this can be moved to an async pre-check with a short timeout
  before wav2vec2.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np

from app.config.settings import settings

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

# Singleton state — loaded once, never reloaded.
_whisper_model = None
_gate_permanently_disabled: bool = False


def _try_load_whisper(model_size: str, beam_size: int):
    """Attempt to load a faster-whisper model.  Returns model or None."""
    try:
        from faster_whisper import WhisperModel  # type: ignore[import]
    except ImportError:
        logger.warning(
            "reading_gate: faster-whisper not installed — gate disabled. "
            "Install with: pip install faster-whisper>=1.0.0",
            extra={"action": "gate_disabled", "reason": "import_error"},
        )
        return None

    try:
        model = WhisperModel(model_size, device="cpu", compute_type="int8")
        logger.info(
            "reading_gate: WhisperModel loaded",
            extra={"model_size": model_size, "beam_size": beam_size},
        )
        return model
    except Exception as exc:
        logger.warning(
            "reading_gate: WhisperModel load failed — gate disabled. error=%r",
            exc,
            extra={"action": "gate_disabled", "reason": "load_error"},
        )
        return None


def _get_whisper_model(model_size: str, beam_size: int):
    """Return the singleton WhisperModel, loading on first call.

    Returns None when the gate should be permanently disabled.
    """
    global _whisper_model, _gate_permanently_disabled
    if _gate_permanently_disabled:
        return None
    if _whisper_model is not None:
        return _whisper_model
    model = _try_load_whisper(model_size, beam_size)
    if model is None:
        _gate_permanently_disabled = True
        return None
    _whisper_model = model
    return _whisper_model


def _transcribe_word_level(
    model,
    audio: np.ndarray,
    sample_rate: int,
    beam_size: int,
) -> list[tuple[str, float, float, float]]:
    """Run faster-whisper word-level transcription.

    Returns list of (word, start_sec, end_sec, avg_logprob) tuples.
    faster-whisper transcribes from a float32 mono array via its API;
    we pass the numpy array as-is.
    """
    # faster-whisper accepts a numpy float32 array directly when sample_rate
    # matches its internal 16kHz requirement (our pipeline guarantees 16kHz).
    segments, _ = model.transcribe(
        audio,
        language="ko",
        beam_size=beam_size,
        word_timestamps=True,
        vad_filter=False,  # VAD would add ~100ms; skip for latency
    )
    words = []
    for seg in segments:
        if seg.words is None:
            continue
        for w in seg.words:
            words.append((w.word, w.start, w.end, w.probability))
    return words


def run_reading_gate(
    audio: np.ndarray,
    sample_rate: int,
    input_text: str,
) -> "str | None":
    """Run the reading-performance pre-filter.

    Returns:
        ``None`` — gate disabled or utterance is a valid attempt.
        ``"reading_performance"`` — mumble / too-quiet / partial utterance.
        ``"audio_off_script"`` — learner said something substantially different.

    The pipeline caller maps the string to a ``ReadingPerformanceNotice``
    and short-circuits phoneme diagnosis.  Returning a string (not the
    model object) keeps this module free of ``app.core.models`` imports,
    which avoids a circular-import risk.
    """
    if not settings.reading_gate_enabled:
        return None

    model = _get_whisper_model(
        settings.reading_gate_whisper_model,
        settings.reading_gate_whisper_beam_size,
    )
    if model is None:
        return None

    try:
        raw_words = _transcribe_word_level(
            model, audio, sample_rate, settings.reading_gate_whisper_beam_size
        )
    except Exception as exc:
        logger.warning(
            "reading_gate: transcription error — gate bypassed. error=%r",
            exc,
            extra={"action": "gate_bypassed", "reason": "transcription_error"},
        )
        return None

    # Build WordEmission objects compatible with detect_reading_performance.
    try:
        from bareun_scoring.reading_performance import (
            WordEmission,
            detect_reading_performance,
        )
    except ImportError:
        logger.warning(
            "reading_gate: bareun_scoring not available — gate bypassed",
            extra={"action": "gate_bypassed", "reason": "import_error"},
        )
        return None

    emissions = [
        WordEmission(
            word=word,
            start=start,
            end=end,
            # faster-whisper ``probability`` is per-word softmax probability [0,1].
            # detect_reading_performance expects ``avg_logprob`` (log-probability).
            # Convert: log(probability), clamp to avoid log(0).
            avg_logprob=float(np.log(max(probability, 1e-6))),
        )
        for word, start, end, probability in raw_words
    ]

    audio_duration = float(len(audio)) / sample_rate

    result = detect_reading_performance(
        canonical_text=input_text,
        word_emissions=emissions,
        audio_duration=audio_duration,
    )

    if result.kind is None:
        return None

    # Map ReadingPerformanceError to notice type string.
    # SUBSTITUTION_LEXICAL / INSERTION_LEXICAL / OMISSION_LEXICAL → off_script
    # (learner said different words; possibly added or omitted 어절)
    # MUMBLING / RESTART / FILLER → reading_performance
    # (acoustic quality issue or disfluency — re-read prompt)
    from bareun_common.taxonomy import ReadingPerformanceError

    lexical_kinds = {
        ReadingPerformanceError.SUBSTITUTION_LEXICAL,
        ReadingPerformanceError.INSERTION_LEXICAL,
        ReadingPerformanceError.OMISSION_LEXICAL,
    }
    if result.kind in lexical_kinds:
        logger.info(
            "reading_gate: audio_off_script",
            extra={"kind": result.kind.value, "detail": result.detail},
        )
        return "audio_off_script"

    logger.info(
        "reading_gate: reading_performance",
        extra={"kind": result.kind.value, "detail": result.detail},
    )
    return "reading_performance"


def reset_for_testing() -> None:
    """Reset singleton state.  Test-only; not imported in production code."""
    global _whisper_model, _gate_permanently_disabled
    _whisper_model = None
    _gate_permanently_disabled = False


__all__ = ["run_reading_gate", "reset_for_testing"]
