"""Tests for jamo decomposition and lazy g2pk2 loading.

The g2pk2-driven paths (``g2pk_pronunciation``, ``g2pk_phoneme_seq``,
``to_g2p_result``) are exercised in integration / demo runs since they
need the mecab-ko dictionary at import time. These unit tests cover the
parts that are pure-Python and fast.
"""

from __future__ import annotations

import pytest
from bareun_g2p import frontend
from bareun_g2p.frontend import pronunciation_to_jamo, reset_g2pk_cache


def test_pronunciation_to_jamo_simple():
    # 국민 is the canonical 비음화 case; its 표기형 jamo is ㄱㅜㄱ ㅁㅣㄴ.
    assert pronunciation_to_jamo("국민") == "ㄱㅜㄱ ㅁㅣㄴ"


def test_pronunciation_to_jamo_applied_rule():
    # Surface form 궁민 (after 비음화) — matches the expected_phoneme_seq in the suite.
    assert pronunciation_to_jamo("궁민") == "ㄱㅜㅇ ㅁㅣㄴ"


def test_pronunciation_to_jamo_no_final_consonant():
    # 사과 has only initial+medial in each syllable.
    assert pronunciation_to_jamo("사과") == "ㅅㅏ ㄱㅘ"


def test_pronunciation_to_jamo_spaces_are_group_separators():
    assert pronunciation_to_jamo("안 녕") == "ㅇㅏㄴ ㄴㅕㅇ"


def test_pronunciation_to_jamo_non_hangul_passthrough():
    # Mixed text keeps non-Hangul verbatim; each Hangul char gets its own group.
    assert pronunciation_to_jamo("API와") == "API ㅇㅘ"


def test_pronunciation_to_jamo_empty_string():
    assert pronunciation_to_jamo("") == ""


def test_lazy_g2pk_loader_only_invoked_on_demand(monkeypatch):
    """Pure-jamo path must not trigger g2pk2 import."""
    reset_g2pk_cache()
    monkeypatch.setattr(
        frontend,
        "_g2pk",
        lambda: (_ for _ in ()).throw(RuntimeError("should not be called")),
    )
    # Decomposing a literal pronunciation does not need g2pk2.
    assert pronunciation_to_jamo("궁민") == "ㄱㅜㅇ ㅁㅣㄴ"
    # But invoking the surface-form converter must call into the loader.
    with pytest.raises(RuntimeError, match="should not be called"):
        frontend.g2pk_pronunciation("궁민")
