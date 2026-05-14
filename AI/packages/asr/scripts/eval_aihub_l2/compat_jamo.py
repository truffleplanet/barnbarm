"""AIHub L2-Korean phone-tier(compatibility jamo) → K-SAMPA mapper.

AIHub 71479/71490 라벨의 phones 시퀀스는 **Hangul Compatibility Jamo**
(U+3130 block, flat) 로 적혀있고, 음절 구조 정보가 없음.
``bareun_g2p.hangul_to_ksampa``는 NFD conjoining jamo 전용이라 직접 못 씀.

매핑 정책 — 외국인 발화 평가 reference 용:
- 자음: 우리 K-SAMPA의 onset 기본형으로 매핑 (ㅎ→hh, ㅅ→s0, ㅈ→c0, ㅊ→ch).
  AIHub는 *실제 발화한 표면 음소*를 한 글자씩 적기 때문에 (release 여부와
  관계없이) 화자가 발음한 자모를 그대로 받아 음향 모델 출력과 비교.
- ㅇ: onset ㅇ는 silent라 corpus에서 미전사. 등장하는 ㅇ는 모두 종성 → "ng".
- 모음: 21종 그대로 매핑 (우리 K-SAMPA의 ee=ㅔ=ㅢ_unused 등 합집합 처리는
  ``bareun_g2p`` 의 NUCLEUS와 동일 규칙).
- ``spn``: special/spurious noise 마커 → ``None`` (호출자가 스킵).

알려진 한계: ㅅ/ㅈ/ㅊ/ㅎ의 onset↔coda 변별이 사라짐. wav2vec2 출력도 동일
인벤토리(s0/c0/ch/hh + 종성 t0)이므로 모델이 "ㅅ-coda를 t0로 인식"한 경우
substitution으로 카운트됨. 이는 PER 절대치를 약간 부풀리지만 L2 평가의
주된 관심사인 음소 수준 일탈은 정상적으로 검출됨.
"""

from __future__ import annotations

# Compatibility-jamo → K-SAMPA. None = drop (silent/noise).
COMPAT_JAMO_TO_KSAMPA: dict[str, str | None] = {
    # 자음 (onset 기준)
    "ㄱ": "k0", "ㄲ": "kk", "ㅋ": "kh",
    "ㄷ": "t0", "ㄸ": "tt", "ㅌ": "th",
    "ㅂ": "p0", "ㅃ": "pp", "ㅍ": "ph",
    "ㅈ": "c0", "ㅉ": "cc", "ㅊ": "ch",
    "ㅅ": "s0", "ㅆ": "ss",
    "ㅎ": "hh",
    "ㄴ": "nn", "ㅁ": "mm", "ㄹ": "ll",
    "ㅇ": "ng",  # AIHub는 onset ㅇ를 미전사 — 등장하는 ㅇ는 종성
    # 모음
    "ㅏ": "aa", "ㅐ": "ee", "ㅑ": "ya", "ㅒ": "ye",
    "ㅓ": "vv", "ㅔ": "ee", "ㅕ": "yv", "ㅖ": "ye",
    "ㅗ": "oo", "ㅘ": "wa", "ㅙ": "we", "ㅚ": "we",
    "ㅛ": "yo",
    "ㅜ": "uu", "ㅝ": "wv", "ㅞ": "we", "ㅟ": "wi",
    "ㅠ": "yu",
    "ㅡ": "xx", "ㅢ": "xi",
    "ㅣ": "ii",
}  # fmt: skip


def aihub_phones_to_ksampa(phones: list[dict]) -> list[str]:
    """AIHub `phonemic.phones` 리스트 → K-SAMPA 음소 시퀀스.

    각 원소는 ``{"phone": "ㅂ", "start": ..., "end": ...}`` 형태.
    ``spn`` 및 매핑 실패 자모는 스킵.
    """
    out: list[str] = []
    for entry in phones:
        ksampa = COMPAT_JAMO_TO_KSAMPA.get(entry["phone"])
        if ksampa is not None:
            out.append(ksampa)
    return out


__all__ = ["COMPAT_JAMO_TO_KSAMPA", "aihub_phones_to_ksampa"]
