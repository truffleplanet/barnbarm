"""TTS backend abstractions and concrete adapters.

`TTSBackend` (in `base`) is the single interface the experiment runner calls;
adapter modules under `api/` and `oss/` implement it for specific vendors.
"""

from bareun_tts.synth.base import BackendError, InputMode, TTSBackend

__all__ = ["BackendError", "InputMode", "TTSBackend"]
