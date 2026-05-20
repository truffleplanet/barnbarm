"""Tests for ksampa_to_jamo — K-SAMPA 토큰 → 호환 자모(compat jamo) 변환.

스크린샷 케이스(c0/oo/mm/wv)와 전체 ONSET∪NUCLEUS∪CODA 커버리지를 검증한다.
"""

from __future__ import annotations

import pytest
from bareun_g2p import ksampa_to_jamo
from bareun_g2p.k_sampa import CODA, NUCLEUS, ONSET
from bareun_g2p.k_sampa_inverse import _KSAMPA_TO_JAMO


# ---------------------------------------------------------------------------
# 스크린샷 케이스 (버그 리포트에서 직접 확인된 값)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("c0", "ㅈ"),
        ("oo", "ㅗ"),
        ("mm", "ㅁ"),
        ("wv", "ㅝ"),
    ],
    ids=["c0->ㅈ", "oo->ㅗ", "mm->ㅁ", "wv->ㅝ"],
)
def test_screenshot_cases(token: str, expected: str) -> None:
    """버그 리포트 스크린샷에서 K-SAMPA가 그대로 보였던 케이스 검증."""
    assert ksampa_to_jamo(token) == expected


# ---------------------------------------------------------------------------
# 알려진 자음 / 모음 케이스
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        # 자음
        ("k0", "ㄱ"),
        ("kk", "ㄲ"),
        ("nn", "ㄴ"),
        ("t0", "ㄷ"),
        ("tt", "ㄸ"),
        ("ll", "ㄹ"),
        ("p0", "ㅂ"),
        ("pp", "ㅃ"),
        ("s0", "ㅅ"),
        ("ss", "ㅆ"),
        ("cc", "ㅉ"),
        ("ch", "ㅊ"),
        ("kh", "ㅋ"),
        ("th", "ㅌ"),
        ("ph", "ㅍ"),
        ("hh", "ㅎ"),
        ("ng", "ㅇ"),
        # 모음
        ("aa", "ㅏ"),
        ("ya", "ㅑ"),
        ("vv", "ㅓ"),
        ("yv", "ㅕ"),
        ("yo", "ㅛ"),
        ("uu", "ㅜ"),
        ("yu", "ㅠ"),
        ("xx", "ㅡ"),
        ("ii", "ㅣ"),
        ("ee", "ㅐ"),  # representative (ㅐ/ㅔ collapsed)
        ("ye", "ㅒ"),  # representative (ㅒ/ㅖ collapsed)
        ("wa", "ㅘ"),
        ("we", "ㅞ"),  # representative (ㅙ/ㅚ/ㅞ collapsed)
        ("wi", "ㅟ"),
        ("xi", "ㅢ"),
    ],
)
def test_known_tokens(token: str, expected: str) -> None:
    assert ksampa_to_jamo(token) == expected


# ---------------------------------------------------------------------------
# 미지 토큰 passthrough (방어적 처리)
# ---------------------------------------------------------------------------


def test_unknown_token_passthrough() -> None:
    """미지 K-SAMPA 토큰은 원본 문자열 그대로 반환해야 한다."""
    assert ksampa_to_jamo("UNKNOWN") == "UNKNOWN"
    assert ksampa_to_jamo("xyz") == "xyz"


def test_empty_token_passthrough() -> None:
    """빈 문자열은 빈 문자열 그대로 반환."""
    assert ksampa_to_jamo("") == ""


# ---------------------------------------------------------------------------
# ONSET∪NUCLEUS∪CODA 전체 커버리지 (드리프트 방지)
# ---------------------------------------------------------------------------


def test_all_onset_values_covered() -> None:
    """ONSET 테이블의 모든 K-SAMPA 값이 _KSAMPA_TO_JAMO에 존재해야 한다."""
    onset_ksampa = {v for v in ONSET.values() if v is not None}
    missing = onset_ksampa - set(_KSAMPA_TO_JAMO)
    assert not missing, f"ONSET K-SAMPA tokens not in _KSAMPA_TO_JAMO: {sorted(missing)}"


def test_all_nucleus_values_covered() -> None:
    """NUCLEUS 테이블의 모든 K-SAMPA 값이 _KSAMPA_TO_JAMO에 존재해야 한다."""
    nucleus_ksampa = set(NUCLEUS.values())
    missing = nucleus_ksampa - set(_KSAMPA_TO_JAMO)
    assert not missing, f"NUCLEUS K-SAMPA tokens not in _KSAMPA_TO_JAMO: {sorted(missing)}"


def test_all_coda_values_covered() -> None:
    """CODA 테이블의 모든 K-SAMPA 값이 _KSAMPA_TO_JAMO에 존재해야 한다."""
    coda_ksampa = set(CODA.values())
    missing = coda_ksampa - set(_KSAMPA_TO_JAMO)
    assert not missing, f"CODA K-SAMPA tokens not in _KSAMPA_TO_JAMO: {sorted(missing)}"


def test_ksampa_to_jamo_values_are_compat_jamo() -> None:
    """_KSAMPA_TO_JAMO의 모든 값이 compat jamo (U+3131..U+3163) 범위여야 한다."""
    for ksampa, jamo in _KSAMPA_TO_JAMO.items():
        cp = ord(jamo)
        assert 0x3131 <= cp <= 0x3163, (
            f"_KSAMPA_TO_JAMO[{ksampa!r}] = {jamo!r} (U+{cp:04X}) is outside compat jamo range"
        )
