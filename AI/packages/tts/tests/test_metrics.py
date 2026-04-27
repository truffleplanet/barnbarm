from __future__ import annotations

from bareun_tts.eval.metrics import cer, edit_distance, per_jamo


def test_edit_distance_identical():
    assert edit_distance("국물", "국물") == 0


def test_edit_distance_single_substitution():
    assert edit_distance("국민", "궁민") == 1


def test_edit_distance_insertion():
    # Single-character insertion to go from "국" to "국민".
    assert edit_distance("국", "국민") == 1


def test_edit_distance_empty_string():
    assert edit_distance("", "") == 0
    assert edit_distance("abc", "") == 3
    assert edit_distance("", "abc") == 3


def test_cer_perfect_match():
    assert cer("궁민", "궁민") == 0.0


def test_cer_single_char_wrong():
    # "국민"(expected) → "궁민"(hypothesis): 1 substitution in 2 chars.
    assert cer("국민", "궁민") == 0.5


def test_cer_ignores_whitespace():
    assert cer("안 녕", "안녕") == 0.0


def test_cer_empty_reference_returns_zero_or_one():
    assert cer("", "") == 0.0
    assert cer("", "hypothesis") == 1.0


def test_per_jamo_detects_single_jamo_diff():
    # 국민(ㄱㅜㄱ ㅁㅣㄴ, flat 6 jamo) vs 궁민(ㄱㅜㅇ ㅁㅣㄴ, flat 6 jamo)
    # — single jamo substitution (ㄱ→ㅇ), so 1/6.
    assert per_jamo("국민", "궁민") == 1 / 6


def test_per_jamo_ignores_whitespace():
    # Syllable-group boundaries (the ASCII spaces our decomposer inserts)
    # are stripped before distance — so "궁민" vs "궁 민" is identical.
    assert per_jamo("궁민", "궁 민") == 0.0
