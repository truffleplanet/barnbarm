from __future__ import annotations

import pytest
from bareun_tts import g2p_frontend
from bareun_tts.g2p_frontend import (
    prepare_input,
    pronunciation_to_jamo,
    reset_g2pk_cache,
)


def test_pronunciation_to_jamo_simple():
    # 국민 is the canonical biumhwa case; its 표기형 jamo is ㄱㅜㄱ ㅁㅣㄴ.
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


def test_prepare_input_raw_passthrough():
    assert prepare_input("국물", "raw") == "국물"


def test_prepare_input_unknown_mode_raises():
    with pytest.raises(ValueError, match="unknown input_mode"):
        prepare_input("국물", "bogus")  # type: ignore[arg-type]


def test_prepare_input_g2p_modes_import_lazy(monkeypatch):
    """`raw` path must not require g2pk2 to be installed."""
    # Force lazy loader to throw if called; raw path should not hit it.
    reset_g2pk_cache()
    monkeypatch.setattr(
        g2p_frontend,
        "_g2pk",
        lambda: (_ for _ in ()).throw(RuntimeError("should not be called")),
    )
    assert prepare_input("국물", "raw") == "국물"
    with pytest.raises(RuntimeError, match="should not be called"):
        prepare_input("국물", "g2p_pron")
