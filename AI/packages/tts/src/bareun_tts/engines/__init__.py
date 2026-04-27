"""Production-ready TTS engine wrappers, decoupled from the experiment harness.

`bareun_tts.synth.*` adapters target the offline evaluation pipeline (one-shot
wav-bytes-out fitting the `TTSBackend` ABC). `bareun_tts.engines.*` is the
counterpart for runtime use: import these from ai-service or any other
package that needs to synthesize speech in a long-lived process.

Currently exposes:
    SupertonicEngine — Supertonic v2 ONNX TTS (Korean-capable, ~66M params)
"""

from bareun_tts.engines.supertonic import (
    SupertonicEngine,
    SupertonicOptions,
    get_default_engine,
)

__all__ = ["SupertonicEngine", "SupertonicOptions", "get_default_engine"]
