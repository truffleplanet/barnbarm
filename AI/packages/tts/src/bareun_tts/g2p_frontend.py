"""g2pK frontend for TTS input preparation.

Produces the three input forms needed by `TTSBackend`:
- `raw`: 문어(orthographic) input, passed through unchanged.
- `g2p_pron`: g2pK's 한글 surface form (발음형).
- `jamo`: the 발음형 decomposed into compatibility jamo, separated per
  syllable by ASCII space — the same format used by `TTSTestCase.variants[_].phoneme_seq`.

`g2pk2` (the maintained fork of g2pk) is loaded lazily so `raw`-only flows
don't pay the import cost and so test environments without the dep can still
exercise the 'raw' path.
"""

from __future__ import annotations

from typing import Literal

from bareun_tts.synth import InputMode

_HANGUL_START = 0xAC00
_HANGUL_END = 0xD7A3

_CHOSEONG = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"  # 19
_JUNGSEONG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"  # 21
_JONGSEONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"  # 28; index 0 = no final

_g2pk_instance = None


def _g2pk():
    global _g2pk_instance
    if _g2pk_instance is None:
        try:
            from g2pk2 import G2p
        except ImportError as e:  # pragma: no cover — exercised at runtime
            raise ImportError(
                "g2pk2 is required for g2p_pron/jamo input modes. "
                "Install with: uv sync --extra frontend"
            ) from e
        _g2pk_instance = G2p()
    return _g2pk_instance


def _decompose_syllable(char: str) -> str:
    """Turn a precomposed Hangul syllable into its compatibility-jamo pieces.

    Non-Hangul characters pass through unchanged. Used only as a building
    block for `pronunciation_to_jamo`.
    """
    code = ord(char)
    if not (_HANGUL_START <= code <= _HANGUL_END):
        return char
    index = code - _HANGUL_START
    cho = index // (21 * 28)
    jung = (index % (21 * 28)) // 28
    jong = index % 28
    pieces = _CHOSEONG[cho] + _JUNGSEONG[jung]
    if jong != 0:
        pieces += _JONGSEONG[jong]
    return pieces


def pronunciation_to_jamo(pronunciation: str) -> str:
    """Decompose a 한글 surface string into space-separated syllable jamo groups.

    '국민' → 'ㄱㅜㄱ ㅁㅣㄴ'; '궁민' → 'ㄱㅜㅇ ㅁㅣㄴ'.

    Non-Hangul characters are preserved verbatim and join the surrounding
    syllable boundary by existing whitespace only. Spaces in the input act
    as explicit syllable-group separators.
    """
    groups: list[str] = []
    buf: list[str] = []
    for ch in pronunciation:
        if ch.isspace():
            if buf:
                groups.append("".join(buf))
                buf = []
            continue
        code = ord(ch)
        if _HANGUL_START <= code <= _HANGUL_END:
            # Each Hangul syllable becomes its own space-separated group.
            if buf:
                groups.append("".join(buf))
                buf = []
            groups.append(_decompose_syllable(ch))
        else:
            buf.append(ch)
    if buf:
        groups.append("".join(buf))
    return " ".join(groups)


def g2pk_pronunciation(text: str) -> str:
    """Run g2pK on `text` and return its 한글 surface output."""
    return _g2pk()(text)


def g2pk_phoneme_seq(text: str) -> str:
    """Return g2pK's 발음형 decomposed into compatibility jamo."""
    return pronunciation_to_jamo(g2pk_pronunciation(text))


def prepare_input(text: str, input_mode: InputMode) -> str:
    """Single entry point the experiment runner calls before `TTSBackend.synthesize`.

    Backends that accept `raw` get the original text; `g2p_pron` gets g2pK's
    한글 발음형; `jamo` gets the jamo-decomposed form. Any other value raises.
    """
    if input_mode == "raw":
        return text
    if input_mode == "g2p_pron":
        return g2pk_pronunciation(text)
    if input_mode == "jamo":
        return g2pk_phoneme_seq(text)
    raise ValueError(f"unknown input_mode: {input_mode!r}")


def reset_g2pk_cache() -> None:
    """Clear the cached g2pK instance. Useful between tests or after config changes."""
    global _g2pk_instance
    _g2pk_instance = None


_ModeCapture = Literal["raw", "g2p_pron", "jamo"]
__all__ = [
    "g2pk_phoneme_seq",
    "g2pk_pronunciation",
    "prepare_input",
    "pronunciation_to_jamo",
    "reset_g2pk_cache",
]
