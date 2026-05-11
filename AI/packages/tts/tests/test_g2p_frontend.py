"""Smoke tests for the bareun_tts.g2p_frontend shim.

The substantive G2P tests moved with the implementation to
``packages/g2p/tests/test_frontend.py``. This file just checks that the
shim still re-exports the names existing TTS callers rely on, and that
``prepare_input`` (which stays here because of the ``InputMode`` dep)
keeps its raw-passthrough contract.
"""

from __future__ import annotations

import pytest
from bareun_tts.g2p_frontend import (
    g2pk_phoneme_seq,
    g2pk_pronunciation,
    prepare_input,
    pronunciation_to_jamo,
    reset_g2pk_cache,
)


def test_shim_reexports_pronunciation_to_jamo():
    # If the re-export breaks, callers like bareun_tts.eval.metrics fail at import.
    assert pronunciation_to_jamo("궁민") == "ㄱㅜㅇ ㅁㅣㄴ"


def test_shim_reexports_lazy_loader_callables():
    # Smoke: just confirm these are callables, not None or missing.
    assert callable(g2pk_pronunciation)
    assert callable(g2pk_phoneme_seq)
    assert callable(reset_g2pk_cache)


def test_prepare_input_raw_passthrough():
    assert prepare_input("국물", "raw") == "국물"


def test_prepare_input_unknown_mode_raises():
    with pytest.raises(ValueError, match="unknown input_mode"):
        prepare_input("국물", "bogus")  # type: ignore[arg-type]
