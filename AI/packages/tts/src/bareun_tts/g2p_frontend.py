"""Backward-compat shim — the real G2P logic moved to ``bareun_g2p.frontend``.

The TTS-specific :func:`prepare_input` lives here because it switches on
:data:`bareun_tts.synth.InputMode`. New code should import G2P helpers
directly from ``bareun_g2p``.
"""

from __future__ import annotations

from bareun_g2p.frontend import (
    g2pk_phoneme_seq,
    g2pk_pronunciation,
    pronunciation_to_jamo,
    reset_g2pk_cache,
)

from bareun_tts.synth import InputMode


def prepare_input(text: str, input_mode: InputMode) -> str:
    """Single entry point the experiment runner calls before ``TTSBackend.synthesize``.

    Backends that accept ``raw`` get the original text; ``g2p_pron`` gets g2pk2's
    한글 발음형; ``jamo`` gets the jamo-decomposed form. Any other value raises.
    """
    if input_mode == "raw":
        return text
    if input_mode == "g2p_pron":
        return g2pk_pronunciation(text)
    if input_mode == "jamo":
        return g2pk_phoneme_seq(text)
    raise ValueError(f"unknown input_mode: {input_mode!r}")


__all__ = [
    "g2pk_phoneme_seq",
    "g2pk_pronunciation",
    "prepare_input",
    "pronunciation_to_jamo",
    "reset_g2pk_cache",
]
