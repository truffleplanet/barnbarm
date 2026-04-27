from __future__ import annotations

import pytest
from bareun_tts.eval.variant_matcher import match_variant
from bareun_tts.eval_schemas import PronunciationVariant


def _pv(pron: str, jamo: str, principal: bool = True) -> PronunciationVariant:
    return PronunciationVariant(pronunciation=pron, phoneme_seq=jamo, is_principal=principal)


def test_single_variant_perfect_match():
    variants = [_pv("궁민", "ㄱㅜㅇ ㅁㅣㄴ", True)]
    result = match_variant("궁민", variants)
    assert result.matched_idx == 0
    assert result.cer == 0.0
    assert result.is_principal is True


def test_picks_closest_of_multiple_variants():
    # 의견란: 원칙 표기 '의견난' (비음화), 허용 '의견란' (유음화)
    variants = [
        _pv("의견난", "ㅇㅢ ㄱㅕㄴ ㄴㅏㄴ", True),
        _pv("의견란", "ㅇㅢ ㄱㅕㄹ ㄹㅏㄴ", False),
    ]
    result = match_variant("의견란", variants)
    assert result.matched_idx == 1
    assert result.is_principal is False


def test_tie_goes_to_earliest_variant():
    variants = [
        _pv("가", "ㄱㅏ", True),
        _pv("가", "ㄱㅏ", False),
    ]
    # Both have CER=0 against "가"; earliest wins.
    result = match_variant("가", variants)
    assert result.matched_idx == 0
    assert result.is_principal is True


def test_empty_variants_raises():
    with pytest.raises(ValueError, match="variants is empty"):
        match_variant("궁민", [])


def test_per_jamo_of_matched_variant_is_computed():
    # ASR output differs from expected by one jamo.
    variants = [_pv("국민", "ㄱㅜㄱ ㅁㅣㄴ", True)]
    result = match_variant("궁민", variants)
    assert result.matched_idx == 0
    # 국민 has 6 jamo, 1 substitution
    assert result.per_jamo == pytest.approx(1 / 6)
