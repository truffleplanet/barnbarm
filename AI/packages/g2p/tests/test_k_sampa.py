"""Tests for hangul (발음형) → K-SAMPA conversion.

Cases lifted from the original ``hangul_to_ksampa.py`` self-test —
real surface forms seen in 서울코퍼스 prono tier, used to verify
the mapping table against ground-truth phoneme labels.
"""

from __future__ import annotations

import pytest
from bareun_g2p.k_sampa import hangul_to_ksampa


@pytest.mark.parametrize(
    ("surface", "expected"),
    [
        ("안녕하심미까", "aa nn nn yv ng hh aa s0 ii mm mm ii kk aa"),
        ("개가", "k0 ee k0 aa"),
        ("서우레", "s0 vv uu ll ee"),
        ("초빠캐쓰요", "ch oo pp aa kh ee ss xx yo"),
        ("조아해여", "c0 oo aa hh ee yv"),
    ],
)
def test_seoul_corpus_prono_examples(surface: str, expected: str) -> None:
    assert " ".join(hangul_to_ksampa(surface)) == expected


def test_skips_non_hangul_characters() -> None:
    # English / digits / punctuation are simply dropped.
    assert hangul_to_ksampa("API와 ABC 123") == ["wa"]


def test_silent_initial_ieung_is_dropped() -> None:
    # 초성 ㅇ has no consonant phoneme; only the medial vowel emits.
    assert hangul_to_ksampa("아") == ["aa"]


def test_unknown_with_raise_mode() -> None:
    # The mapping is total over standard Korean jamo, so to exercise the
    # raise branch we craft an arbitrary in-range nucleus codepoint by
    # asking the function to choke on unknown handling. The existing
    # mappings are exhaustive, so this is a smoke test for the mode flag.
    assert hangul_to_ksampa("가", on_unknown="raise") == ["k0", "aa"]
