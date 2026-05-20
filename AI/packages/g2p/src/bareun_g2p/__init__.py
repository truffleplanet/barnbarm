"""G2P (grapheme-to-phoneme) engine.

Input: standard Korean text (str).
Outputs: phoneme sequence (TTS input), display pronunciation, rule traces.

Public surface — see :mod:`bareun_g2p.frontend` for the actual implementation.
"""

from bareun_g2p.frontend import (
    g2p_cache_info,
    g2pk_phoneme_seq,
    g2pk_pronunciation,
    pronunciation_to_jamo,
    reset_g2p_result_cache,
    reset_g2pk_cache,
    to_g2p_result,
    to_g2p_result_cached,
)
from bareun_g2p.k_sampa import hangul_to_ksampa
from bareun_g2p.k_sampa_inverse import ksampa_to_hangul, ksampa_to_hangul_candidates, ksampa_to_jamo

__all__ = [
    "g2p_cache_info",
    "g2pk_phoneme_seq",
    "g2pk_pronunciation",
    "hangul_to_ksampa",
    "ksampa_to_hangul",
    "ksampa_to_hangul_candidates",
    "ksampa_to_jamo",
    "pronunciation_to_jamo",
    "reset_g2p_result_cache",
    "reset_g2pk_cache",
    "to_g2p_result",
    "to_g2p_result_cached",
]
