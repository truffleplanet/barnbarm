"""K-SAMPA → 한글 자모 표시 테이블 드리프트 방지 가드.

``bareun_feedback.templates.KSAMPA_TO_JAMO`` 는 음소(canonical/realized)를
학습자용 한글 자모로 렌더하는 표시 테이블이며, ``bareun_g2p`` 의 단일 진실
공급원 ``_KSAMPA_TO_JAMO`` (preferred 테이블에서 자동 생성)를 손으로 복제한
사본이다. g2p 에 음소가 추가/삭제됐는데 이 사본이 갱신되지 않으면
``render_phoneme`` 이 미지 토큰을 K-SAMPA 코드 그대로 돌려주어(``.get(p, p)``)
사용자에게 영문 음소 코드(k0/nn/ll…)가 노출되는 버그가 재발한다.

값(자모) 자체는 표시 선호도에 따라 의도적으로 다를 수 있으므로(예: ``ee`` 는
g2p preferred ㅐ vs 표시 테이블 ㅔ) 키 집합만 비교한다. 핵심 불변식은
"표시 테이블이 g2p 인벤토리(onset/nucleus/coda)를 빠짐없이 커버한다" 이다.
"""

from __future__ import annotations

from bareun_feedback.templates import KSAMPA_TO_JAMO, render_phoneme
from bareun_g2p.k_sampa_inverse import _KSAMPA_TO_JAMO

# 호환 자모(Hangul Compatibility Jamo) 블록 경계. 렌더 결과의 모든 글자가 이
# 범위 안이면 학습자가 읽을 한글 자모이고, k0/nn 같은 K-SAMPA ASCII 코드가 아니다.
_COMPAT_JAMO_LO = 0x3130
_COMPAT_JAMO_HI = 0x318F


def test_display_table_covers_g2p_inventory():
    """KSAMPA_TO_JAMO 키셋이 g2p _KSAMPA_TO_JAMO 키셋과 정확히 일치한다."""
    source = set(_KSAMPA_TO_JAMO)
    display = set(KSAMPA_TO_JAMO)

    assert source, "g2p _KSAMPA_TO_JAMO 가 비어 있습니다 — 소스 import 실패?"

    missing = sorted(source - display)
    extra = sorted(display - source)

    assert not missing, (
        f"KSAMPA_TO_JAMO 가 g2p 인벤토리 음소를 누락했습니다: {missing}. "
        "bareun_g2p 에 음소가 추가됐는데 templates.py 표시 테이블이 갱신되지 "
        "않았습니다 — render_phoneme 이 해당 토큰을 K-SAMPA 코드 그대로 "
        "노출합니다. k_sampa_inverse.py 의 preferred 테이블 변경에 맞춰 "
        "KSAMPA_TO_JAMO 를 갱신하세요."
    )
    assert not extra, (
        f"KSAMPA_TO_JAMO 에 g2p 인벤토리에 없는 음소가 있습니다: {extra}. "
        "g2p 에서 제거됐거나 오타입니다."
    )


def test_render_phoneme_never_leaks_ksampa_code():
    """모든 g2p 토큰에 대해 render_phoneme 이 한글 자모를 돌려준다(코드 노출 X)."""
    for token in sorted(_KSAMPA_TO_JAMO):
        rendered = render_phoneme(token)
        assert rendered != token, (
            f"render_phoneme({token!r}) 가 입력 K-SAMPA 코드를 그대로 반환 — "
            "표시 테이블 누락으로 사용자에게 음소 코드가 노출됩니다."
        )
        assert rendered and all(
            _COMPAT_JAMO_LO <= ord(ch) <= _COMPAT_JAMO_HI for ch in rendered
        ), f"render_phoneme({token!r}) = {rendered!r} 이 한글 자모가 아닙니다."
