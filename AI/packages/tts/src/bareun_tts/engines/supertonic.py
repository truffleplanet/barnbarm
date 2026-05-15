"""Supertonic v2 TTS engine — production-ready wrapper.

Supertonic is a 66M-param flow-matching ONNX TTS from Supertone Inc. It runs
on CPU at ~167x realtime (M4 Pro), supports Korean (`lang="ko"`), and ships
preset voices M1-M5 / F1-F5. There is no zero-shot voice clone - speaker
identity is fixed by the chosen preset.

Licenses: package code MIT; underlying model weights are OpenRAIL-M (commercial
use permitted with use-restriction clauses - verify use case fits).

This module is the **single import surface** the rest of the system uses:

    from bareun_tts.engines import SupertonicEngine, SupertonicOptions
    engine = SupertonicEngine()                          # lazy-loads on first synth
    wav, sr = engine.synthesize("안녕하세요", SupertonicOptions(voice="F2"))
    wav_bytes = engine.synthesize_wav_bytes("안녕하세요")

Long-lived processes (FastAPI workers, batch scripts) should reuse one engine
per worker. `get_default_engine()` returns a process-wide singleton for that
case.

The experiment-harness `TTSBackend` adapter wraps this same engine — see
`bareun_tts.synth.oss.supertonic`.
"""

from __future__ import annotations

import io
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from bareun_common.logging_util import get_logger

if TYPE_CHECKING:
    import numpy as np

logger = get_logger(__name__)

# Supertonic publishes preset voice JSONs under these names; we re-export
# the list so callers can iterate without depending on the upstream package.
SUPERTONIC_VOICES: tuple[str, ...] = (
    "M1",
    "M2",
    "M3",
    "M4",
    "M5",
    "F1",
    "F2",
    "F3",
    "F4",
    "F5",
)

# Languages Supertonic v2 advertises support for.
SUPERTONIC_LANGUAGES: tuple[str, ...] = ("en", "ko", "es", "pt", "fr")


@dataclass(frozen=True)
class SupertonicOptions:
    """Per-call synthesis parameters.

    `frozen=True` so options can be safely shared across threads / cached.
    Use `dataclasses.replace(opts, voice="F4")` to derive a variant.
    """

    voice: str = "F2"
    language: str = "ko"
    speed: float = 1.05  # supertonic README: 0.9-1.5
    total_steps: int = 5  # higher = better quality, slower
    silence_duration: float = 0.3  # silence between auto-chunks
    max_chunk_length: int | None = None  # None = supertonic default chunking


class SupertonicEngine:
    """Thread-safe Supertonic TTS engine wrapping `supertonic.TTS`.

    The underlying ONNX session is lazily created on first synthesize (the
    first call also downloads ~260MB of model weights if `auto_download=True`).
    `synthesize` is serialized with a lock — ONNX runtime is not guaranteed
    thread-safe across concurrent calls into the same session.

    For ai-service: instantiate once per worker, hold the reference for the
    process lifetime. Do NOT recreate per request.
    """

    def __init__(
        self,
        *,
        model: str = "supertonic-2",
        model_dir: str | Path | None = None,
        auto_download: bool = True,
        intra_op_num_threads: int | None = None,
        inter_op_num_threads: int | None = None,
    ) -> None:
        self._model_name = model
        self._model_dir = model_dir
        self._auto_download = auto_download
        self._intra_op_num_threads = intra_op_num_threads
        self._inter_op_num_threads = inter_op_num_threads
        self._tts = None
        self._sample_rate: int | None = None
        self._voice_styles: dict[str, object] = {}
        self._load_lock = threading.Lock()
        self._synth_lock = threading.Lock()

    @property
    def sample_rate(self) -> int:
        """Output sample rate (Hz). Triggers model load if not yet loaded."""
        if self._sample_rate is None:
            self._ensure_loaded()
        assert self._sample_rate is not None
        return self._sample_rate

    @property
    def is_loaded(self) -> bool:
        return self._tts is not None

    def _ensure_loaded(self) -> None:
        if self._tts is not None:
            return
        with self._load_lock:
            if self._tts is not None:
                return
            try:
                from supertonic import TTS  # type: ignore[import-not-found]
            except ImportError as e:  # pragma: no cover — runtime only
                logger.error(
                    "Supertonic engine load failed — missing dependency",
                    exc_info=True,
                    extra={
                        "missing_package": "supertonic",
                        "model_name": self._model_name,
                        "error_type": type(e).__name__,
                    },
                )
                raise ImportError(
                    "supertonic is required. Install with: uv pip install supertonic"
                ) from e
            kwargs: dict = {
                "model": self._model_name,
                "auto_download": self._auto_download,
            }
            if self._model_dir is not None:
                kwargs["model_dir"] = self._model_dir
            if self._intra_op_num_threads is not None:
                kwargs["intra_op_num_threads"] = self._intra_op_num_threads
            if self._inter_op_num_threads is not None:
                kwargs["inter_op_num_threads"] = self._inter_op_num_threads
            self._tts = TTS(**kwargs)
            self._sample_rate = int(getattr(self._tts, "sample_rate", 44100))
            logger.info(
                "Supertonic engine loaded",
                extra={
                    "model_name": self._model_name,
                    "sample_rate": self._sample_rate,
                    "auto_download": self._auto_download,
                },
            )

    def _voice_style(self, voice_name: str):
        """Resolve and memoize Style objects per voice name (per-instance dict)."""
        cached = self._voice_styles.get(voice_name)
        if cached is not None:
            return cached
        self._ensure_loaded()
        assert self._tts is not None
        style = self._tts.get_voice_style(voice_name=voice_name)
        self._voice_styles[voice_name] = style
        return style

    def synthesize(
        self,
        text: str,
        options: SupertonicOptions | None = None,
    ) -> tuple[np.ndarray, int]:
        """Synthesize `text` and return (wav, sample_rate).

        Returns a 1-D float32 numpy array (the upstream returns shape (1, N);
        we squeeze for ergonomics — callers wanting batch should use the
        upstream `tts.synthesize` directly).
        """
        opts = options or SupertonicOptions()
        if opts.voice not in SUPERTONIC_VOICES:
            raise ValueError(f"Unknown voice {opts.voice!r}; expected one of {SUPERTONIC_VOICES}")
        if opts.language not in SUPERTONIC_LANGUAGES:
            raise ValueError(
                f"Unsupported language {opts.language!r}; expected one of {SUPERTONIC_LANGUAGES}"
            )
        self._ensure_loaded()
        assert self._tts is not None and self._sample_rate is not None

        style = self._voice_style(opts.voice)

        kwargs: dict = {
            "text": text,
            "voice_style": style,
            "total_steps": opts.total_steps,
            "speed": opts.speed,
            "silence_duration": opts.silence_duration,
            "lang": opts.language,
        }
        if opts.max_chunk_length is not None:
            kwargs["max_chunk_length"] = opts.max_chunk_length

        with self._synth_lock:
            wav, _duration = self._tts.synthesize(**kwargs)

        # Upstream returns shape (1, N); squeeze leading batch dim for callers.
        if hasattr(wav, "shape") and len(wav.shape) == 2 and wav.shape[0] == 1:
            wav = wav[0]
        return wav, self._sample_rate

    def synthesize_wav_bytes(
        self,
        text: str,
        options: SupertonicOptions | None = None,
    ) -> bytes:
        """Synthesize `text` and return PCM_16 RIFF/WAV bytes.

        Convenience for HTTP responses / file writes. Uses `soundfile` to
        encode; falls back to `wave` stdlib if soundfile is absent.
        """
        wav, sr = self.synthesize(text, options)
        return _encode_wav_pcm16(wav, sr)

    def with_options(self, **overrides) -> SupertonicOptions:
        """Build an options dataclass from defaults + overrides."""
        return replace(SupertonicOptions(), **overrides)

    def close(self) -> None:
        """Release the ONNX session. Subsequent calls reload the model."""
        self._voice_styles.clear()
        self._tts = None
        self._sample_rate = None


# ---------------------------------------------------------------------------
# Module-level default engine — convenience for FastAPI workers and one-off
# scripts that don't want to thread an engine instance through call sites.
# ---------------------------------------------------------------------------

_default_engine: SupertonicEngine | None = None
_default_engine_lock = threading.Lock()


def get_default_engine(**kwargs) -> SupertonicEngine:
    """Return a process-wide SupertonicEngine, creating it on first call.

    Pass kwargs only on the first call; later calls ignore them and return
    the existing instance. Use `reset_default_engine()` if you must change
    construction args.
    """
    global _default_engine
    if _default_engine is None:
        with _default_engine_lock:
            if _default_engine is None:
                _default_engine = SupertonicEngine(**kwargs)
    return _default_engine


def reset_default_engine() -> None:
    """Drop the module-level engine. Mainly for tests / hot reload."""
    global _default_engine
    with _default_engine_lock:
        if _default_engine is not None:
            _default_engine.close()
        _default_engine = None


def _encode_wav_pcm16(wav, sample_rate: int) -> bytes:
    """Encode a 1-D or 2-D float wav array to PCM_16 RIFF/WAV bytes."""
    try:
        import soundfile as sf

        buf = io.BytesIO()
        sf.write(buf, wav, sample_rate, format="WAV", subtype="PCM_16")
        return buf.getvalue()
    except ImportError:
        # Stdlib fallback: hand-roll PCM_16 from a numpy array.
        import wave

        import numpy as np

        arr = np.asarray(wav)
        if arr.ndim == 1:
            arr = arr[None, :]
        # supertonic returns float in [-1, 1] (squeezed by caller in synthesize).
        clipped = np.clip(arr, -1.0, 1.0)
        pcm = (clipped * 32767.0).astype("<i2")
        # Interleave channels: shape (channels, N) -> (N, channels)
        interleaved = pcm.T.tobytes()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(arr.shape[0])
            w.setsampwidth(2)
            w.setframerate(sample_rate)
            w.writeframes(interleaved)
        return buf.getvalue()
