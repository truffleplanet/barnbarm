"""한글 발음형 → K-SAMPA 음소 시퀀스 (ASR vocab과 동일 인벤토리).

전제: 입력은 이미 발음형 한글 (연음/비음화/경음화 등 음운규칙 적용된 surface).
g2pk2의 ``descriptive=False`` 출력이나 서울코퍼스 prono tier가 그러함.

알고리즘:
  1. 한글 음절을 NFD 분해해 (초성, 중성, 종성)으로 쪼갬
  2. 각 자모를 K-SAMPA로 매핑
  3. 초성 ㅇ는 묵음. 종성 없음도 패스.
  4. 한글이 아닌 문자는 무시

산출 음소 36개 = ASR 학습 vocab(``vocab.json``)과 정확히 일치하므로
``bareun_asr.PhonemeRecognizer`` 출력과 직접 시퀀스 비교 가능.

원본은 학습 데이터 라벨링용 ``AI/data/dataset_build/scripts/hangul_to_ksampa.py``
(gitignored). 추론·서빙·데모 코드가 안전하게 import할 수 있도록 패키지로 승격.
"""

from __future__ import annotations

import unicodedata

# 초성 (Choseong U+1100..U+1112) — ㅇ는 묵음.
ONSET: dict[str, str | None] = {
    "ᄀ": "k0", "ᄁ": "kk", "ᄂ": "nn", "ᄃ": "t0", "ᄄ": "tt",
    "ᄅ": "ll", "ᄆ": "mm", "ᄇ": "p0", "ᄈ": "pp", "ᄉ": "s0",
    "ᄊ": "ss", "ᄋ": None,
    "ᄌ": "c0", "ᄍ": "cc", "ᄎ": "ch", "ᄏ": "kh", "ᄐ": "th",
    "ᄑ": "ph", "ᄒ": "hh",
}  # fmt: skip

# 중성 (Jungseong U+1161..U+1175) — 21종.
NUCLEUS: dict[str, str] = {
    "ᅡ": "aa", "ᅢ": "ee", "ᅣ": "ya", "ᅤ": "ye",
    "ᅥ": "vv", "ᅦ": "ee", "ᅧ": "yv", "ᅨ": "ye",
    "ᅩ": "oo", "ᅪ": "wa", "ᅫ": "we", "ᅬ": "we",
    "ᅭ": "yo", "ᅮ": "uu", "ᅯ": "wv", "ᅰ": "we",
    "ᅱ": "wi", "ᅲ": "yu", "ᅳ": "xx", "ᅴ": "xi", "ᅵ": "ii",
}  # fmt: skip

# 종성 (Jongseong U+11A8..U+11C2) — 발음형이면 7-coda + 일부만 등장하지만
# 표준 발음 매핑 전부 포함.
CODA: dict[str, str] = {
    "ᆨ": "k0", "ᆩ": "k0", "ᆪ": "k0",
    "ᆫ": "nn", "ᆬ": "nn", "ᆭ": "nn",
    "ᆮ": "t0",
    "ᆯ": "ll", "ᆰ": "k0", "ᆱ": "mm",
    "ᆲ": "ll", "ᆳ": "ll", "ᆴ": "ll",
    "ᆵ": "p0", "ᆶ": "ll",
    "ᆷ": "mm",
    "ᆸ": "p0", "ᆹ": "p0",
    "ᆺ": "t0", "ᆻ": "t0",
    "ᆼ": "ng",
    "ᆽ": "t0", "ᆾ": "t0",
    "ᆿ": "k0", "ᇀ": "t0", "ᇁ": "p0",
    "ᇂ": "t0",
}  # fmt: skip


def hangul_to_ksampa(text: str, *, on_unknown: str = "skip") -> list[str]:
    """발음형 한글을 K-SAMPA 음소 list로 변환.

    Parameters
    ----------
    text:
        발음형 한글 (g2pk2 출력 또는 서울코퍼스 utt.prono.).
    on_unknown:
        ``"skip"`` (기본) | ``"raise"``. 한글 syllable인데 자모 분해 후
        매핑 실패한 경우의 처리.

    Returns
    -------
    list of K-SAMPA phoneme strings, e.g. ``["aa", "nn", "yv", "ng"]``.
    """
    nfd = unicodedata.normalize("NFD", text)
    phonemes: list[str] = []

    for ch in nfd:
        cp = ord(ch)
        if 0x1100 <= cp <= 0x1112:
            ph = ONSET.get(ch)
            if ph is not None:
                phonemes.append(ph)
        elif 0x1161 <= cp <= 0x1175:
            ph_n = NUCLEUS.get(ch)
            if ph_n is None:
                if on_unknown == "raise":
                    raise ValueError(f"unknown nucleus: {ch} U+{cp:04X}")
            else:
                phonemes.append(ph_n)
        elif 0x11A8 <= cp <= 0x11C2:
            ph_c = CODA.get(ch)
            if ph_c is None:
                if on_unknown == "raise":
                    raise ValueError(f"unknown coda: {ch} U+{cp:04X}")
            else:
                phonemes.append(ph_c)
        # else: 공백/영문/특수기호 — 무시.

    return phonemes


__all__ = ["CODA", "NUCLEUS", "ONSET", "hangul_to_ksampa"]
