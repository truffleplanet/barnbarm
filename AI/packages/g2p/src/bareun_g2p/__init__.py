"""G2P (grapheme-to-phoneme) engine.

Input: standard Korean text (str).
Outputs: phoneme sequence (TTS input), display pronunciation, rule traces.

Public surface — see :mod:`bareun_g2p.frontend` for the actual implementation.
"""

from bareun_g2p.frontend import (
    g2pk_phoneme_seq,
    g2pk_pronunciation,
    pronunciation_to_jamo,
    reset_g2pk_cache,
    to_g2p_result,
)
from bareun_g2p.k_sampa import hangul_to_ksampa

__all__ = [
    "g2pk_phoneme_seq",
    "g2pk_pronunciation",
    "hangul_to_ksampa",
    "pronunciation_to_jamo",
    "reset_g2pk_cache",
    "to_g2p_result",
]
