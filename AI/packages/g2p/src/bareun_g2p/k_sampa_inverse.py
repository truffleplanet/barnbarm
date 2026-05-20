"""K-SAMPA 음소 시퀀스 → 한글 surface form 역변환 (WS2).

정방향 ``hangul_to_ksampa``는 발음형 한글의 음운규칙이 이미 적용된 자모를
K-SAMPA로 떨어뜨린다. 본 모듈은 그 결과 시퀀스(또는 wav2vec2 ASR 출력)를
사람이 읽을 surface 한글로 되돌린다.

알고리즘 (음운규칙 미적용, surface form 복원만):
  1. 토큰을 onset-nucleus-(coda?) 패턴으로 그루핑.
     - nucleus(모음 K-SAMPA) 등장 → 새 음절 시작.
     - nucleus 직전의 자음은 onset.
     - nucleus 직후 자음이 또 자음(둘째 자음 뒤에 모음) 형태로 오면, 첫째는
       현 음절 coda, 둘째는 다음 음절 onset (한국어는 단일 coda).
     - 모음으로 시작하는 음절은 onset = ㅇ.
  2. K-SAMPA→자모 역매핑은 정방향 ``ONSET/NUCLEUS/CODA`` 테이블을 reverse.
     모호 K-SAMPA(예: coda ``t0``)는 7-종성 규범형(ㄷ) 선호.
  3. 한글 음절 조립: ``chr(0xAC00 + L*588 + V*28 + T)``
     L: 초성 인덱스 (0..18), V: 중성 인덱스 (0..20), T: 종성 인덱스 (0..27).

본 모듈은 ASR 출력의 round-trip 복원 + UI 표시용이며, 음운규칙 역변환은
하지 않는다(예: ``["k0","uu","ng","mm","uu","ll"]`` → "궁물", "국물" 아님).
"""

from __future__ import annotations

from bareun_common.logging_util import get_logger
from bareun_common.schemas import PhonemeTimestamp

from bareun_g2p.k_sampa import CODA, NUCLEUS, ONSET

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Forward-table jamo indices (Hangul 조합 공식 입력)
# ---------------------------------------------------------------------------

# 초성 19종 (U+1100..U+1112). 합성 공식의 L 인덱스 순서.
_CHOSEONG_JAMO: list[str] = [
    "ᄀ", "ᄁ", "ᄂ", "ᄃ", "ᄄ", "ᄅ", "ᄆ", "ᄇ", "ᄈ", "ᄉ",
    "ᄊ", "ᄋ", "ᄌ", "ᄍ", "ᄎ", "ᄏ", "ᄐ", "ᄑ", "ᄒ",
]  # fmt: skip

# 중성 21종 (U+1161..U+1175). V 인덱스 순서.
_JUNGSEONG_JAMO: list[str] = [
    "ᅡ", "ᅢ", "ᅣ", "ᅤ", "ᅥ", "ᅦ", "ᅧ", "ᅨ",
    "ᅩ", "ᅪ", "ᅫ", "ᅬ", "ᅭ", "ᅮ", "ᅯ", "ᅰ",
    "ᅱ", "ᅲ", "ᅳ", "ᅴ", "ᅵ",
]  # fmt: skip

# 종성 27종 (U+11A8..U+11C2). T 인덱스 1..27 (0은 종성 없음).
_JONGSEONG_JAMO: list[str] = [
    "ᆨ", "ᆩ", "ᆪ", "ᆫ", "ᆬ", "ᆭ", "ᆮ", "ᆯ", "ᆰ", "ᆱ",
    "ᆲ", "ᆳ", "ᆴ", "ᆵ", "ᆶ", "ᆷ", "ᆸ", "ᆹ", "ᆺ", "ᆻ",
    "ᆼ", "ᆽ", "ᆾ", "ᆿ", "ᇀ", "ᇁ", "ᇂ",
]  # fmt: skip

_CHOSEONG_INDEX: dict[str, int] = {ch: i for i, ch in enumerate(_CHOSEONG_JAMO)}
_JUNGSEONG_INDEX: dict[str, int] = {ch: i for i, ch in enumerate(_JUNGSEONG_JAMO)}
# 종성은 1부터 — 0은 "종성 없음"으로 예약.
_JONGSEONG_INDEX: dict[str, int] = {ch: i + 1 for i, ch in enumerate(_JONGSEONG_JAMO)}

_HANGUL_BASE = 0xAC00


# ---------------------------------------------------------------------------
# K-SAMPA → 자모 역매핑 (preferred-form policy)
# ---------------------------------------------------------------------------
#
# 정방향 NUCLEUS는 ee=ㅐ/ㅔ, we=ㅚ/ㅙ/ㅞ 다대일이므로 역매핑 시 대표형 1개를
# 채택. 데이터셋 manifest의 빈도를 고려해 발음형 한글 표기에서 흔히 쓰이는
# 형태를 선택:
#   - ee  → ㅐ (단모음, /ɛ/와 동일하지만 ㅐ가 발음형에서 더 빈번)
#   - we  → ㅞ (이중모음, ㅚ/ㅙ 모두 [we]로 발음형 흡수)
# CODA는 7-종성 규범형(ㄱ, ㄴ, ㄷ, ㄹ, ㅁ, ㅂ, ㅇ)으로 떨어진 코다 K-SAMPA를
# 그 7형 중 가장 단순한 단일 자모로 매핑.
#
# 모든 후보를 알고 싶을 때는 ``_NUCLEUS_CANDIDATES`` / ``_CODA_CANDIDATES``
# 사용 (보조 함수 ``ksampa_to_hangul_candidates``).

_ONSET_PREFERRED: dict[str, str] = {
    "k0": "ᄀ", "kk": "ᄁ", "nn": "ᄂ", "t0": "ᄃ", "tt": "ᄄ",
    "ll": "ᄅ", "mm": "ᄆ", "p0": "ᄇ", "pp": "ᄈ", "s0": "ᄉ",
    "ss": "ᄊ",
    "c0": "ᄌ", "cc": "ᄍ", "ch": "ᄎ", "kh": "ᄏ", "th": "ᄐ",
    "ph": "ᄑ", "hh": "ᄒ",
}  # fmt: skip

_NUCLEUS_PREFERRED: dict[str, str] = {
    "aa": "ᅡ", "ee": "ᅢ", "ya": "ᅣ", "ye": "ᅤ",
    "vv": "ᅥ", "yv": "ᅧ",
    "oo": "ᅩ", "wa": "ᅪ", "we": "ᅰ",
    "yo": "ᅭ", "uu": "ᅮ", "wv": "ᅯ",
    "wi": "ᅱ", "yu": "ᅲ", "xx": "ᅳ", "xi": "ᅴ", "ii": "ᅵ",
}  # fmt: skip

_CODA_PREFERRED: dict[str, str] = {
    "k0": "ᆨ",  # ㄱ
    "nn": "ᆫ",  # ㄴ
    "t0": "ᆮ",  # ㄷ (7-종성 규범; ㅅ/ㅈ/ㅊ/ㅌ/ㅎ도 t0)
    "ll": "ᆯ",  # ㄹ
    "mm": "ᆷ",  # ㅁ
    "p0": "ᆸ",  # ㅂ
    "ng": "ᆼ",  # ㅇ
}

# 다중 후보 (분석/회귀용). _PREFERRED와 첫 원소를 일치시켜 두면 lookup이 단순.
_NUCLEUS_CANDIDATES: dict[str, list[str]] = {
    "aa": ["ᅡ"],
    "ee": ["ᅢ", "ᅦ"],  # ㅐ/ㅔ
    "ya": ["ᅣ"],
    "ye": ["ᅤ", "ᅨ"],  # ㅒ/ㅖ
    "vv": ["ᅥ"],
    "yv": ["ᅧ"],
    "oo": ["ᅩ"],
    "wa": ["ᅪ"],
    "we": ["ᅰ", "ᅫ", "ᅬ"],  # ㅞ/ㅙ/ㅚ
    "yo": ["ᅭ"],
    "uu": ["ᅮ"],
    "wv": ["ᅯ"],
    "wi": ["ᅱ"],
    "yu": ["ᅲ"],
    "xx": ["ᅳ"],
    "xi": ["ᅴ"],
    "ii": ["ᅵ"],
}

_CODA_CANDIDATES: dict[str, list[str]] = {
    "k0": ["ᆨ"],  # ㄱ (ㄲ/ㄳ/ㄺ/ㅋ 등 K-SAMPA에선 모두 k0이지만 surface 7-종성은 ㄱ)
    "nn": ["ᆫ"],  # ㄴ
    "t0": ["ᆮ"],  # ㄷ (7-종성 규범)
    "ll": ["ᆯ"],  # ㄹ
    "mm": ["ᆷ"],  # ㅁ
    "p0": ["ᆸ"],  # ㅂ
    "ng": ["ᆼ"],  # ㅇ
}


# ---------------------------------------------------------------------------
# 정방향 테이블 sanity check (모듈 로드 시 1회)
# ---------------------------------------------------------------------------
#
# 정방향 ONSET이 변경되었는데 본 모듈의 _ONSET_PREFERRED가 갱신되지 않으면
# round-trip이 깨진다. 정방향 ``hangul_to_ksampa``의 산출 K-SAMPA가
# _ONSET_PREFERRED / _NUCLEUS_PREFERRED / _CODA_PREFERRED의 키 집합과
# 일치하는지 검증.


def _verify_inverse_tables_consistent() -> None:
    """정방향 테이블과 역방향 preferred 테이블의 키 집합 sanity check.

    불일치 시 WARN 로그(어느 테이블의 어느 항목인지 명시) + RuntimeError 발생.
    silent fallback 금지 — 자모 round-trip이 깨진 상태로 모듈 import 되면
    프로덕션에서 surface form 복원이 silent하게 잘못된 한글 출력.
    """
    forward_onset_ksampa = {v for v in ONSET.values() if v is not None}
    forward_nucleus_ksampa = set(NUCLEUS.values())
    forward_coda_ksampa = set(CODA.values())

    inverse_onset = set(_ONSET_PREFERRED)
    inverse_nucleus = set(_NUCLEUS_PREFERRED)
    inverse_coda = set(_CODA_PREFERRED)

    if forward_onset_ksampa != inverse_onset:
        missing = sorted(forward_onset_ksampa - inverse_onset)
        extra = sorted(inverse_onset - forward_onset_ksampa)
        logger.warning(
            "k_sampa_inverse table mismatch — ONSET",
            extra={
                "table": "ONSET",
                "missing": missing,
                "extra": extra,
                "forward_size": len(forward_onset_ksampa),
                "inverse_size": len(inverse_onset),
            },
        )
        raise RuntimeError(
            f"ONSET inverse table out of sync. missing={missing} extra={extra}"
        )
    if forward_nucleus_ksampa != inverse_nucleus:
        missing = sorted(forward_nucleus_ksampa - inverse_nucleus)
        extra = sorted(inverse_nucleus - forward_nucleus_ksampa)
        logger.warning(
            "k_sampa_inverse table mismatch — NUCLEUS",
            extra={
                "table": "NUCLEUS",
                "missing": missing,
                "extra": extra,
                "forward_size": len(forward_nucleus_ksampa),
                "inverse_size": len(inverse_nucleus),
            },
        )
        raise RuntimeError(
            f"NUCLEUS inverse table out of sync. missing={missing} extra={extra}"
        )
    if forward_coda_ksampa != inverse_coda:
        missing = sorted(forward_coda_ksampa - inverse_coda)
        extra = sorted(inverse_coda - forward_coda_ksampa)
        logger.warning(
            "k_sampa_inverse table mismatch — CODA",
            extra={
                "table": "CODA",
                "missing": missing,
                "extra": extra,
                "forward_size": len(forward_coda_ksampa),
                "inverse_size": len(inverse_coda),
            },
        )
        raise RuntimeError(
            f"CODA inverse table out of sync. missing={missing} extra={extra}"
        )


_verify_inverse_tables_consistent()


# ---------------------------------------------------------------------------
# K-SAMPA 토큰 분류 헬퍼
# ---------------------------------------------------------------------------

# 자음 K-SAMPA: ONSET의 정방향 값(non-None) | CODA의 정방향 값.
_CONSONANT_KSAMPA: frozenset[str] = frozenset(
    {v for v in ONSET.values() if v is not None} | set(CODA.values())
)
# 모음 K-SAMPA: NUCLEUS 정방향 값.
_VOWEL_KSAMPA: frozenset[str] = frozenset(NUCLEUS.values())
# coda 전용으로 만 등장하는 자음 (onset에 없음): ng (받침 ㅇ).
# - "ng"는 한국어 음절 초성으로 나올 수 없으므로 자음 클러스터 모호성에서
#   항상 coda로 해결한다.
_CODA_ONLY_KSAMPA: frozenset[str] = frozenset(
    set(CODA.values()) - {v for v in ONSET.values() if v is not None}
)


def _is_vowel(tok: str) -> bool:
    return tok in _VOWEL_KSAMPA


def _is_consonant(tok: str) -> bool:
    return tok in _CONSONANT_KSAMPA


# ---------------------------------------------------------------------------
# 음절 조립
# ---------------------------------------------------------------------------


def _compose_syllable(
    onset_jamo: str | None,
    nucleus_jamo: str,
    coda_jamo: str | None,
) -> str:
    """한글 음절 1글자 조립.

    onset_jamo=None이면 ㅇ(묵음 초성) 사용. coda_jamo=None이면 종성 없음.
    """
    if onset_jamo is None:
        onset_jamo = "ᄋ"  # 묵음 초성 ㅇ
    l_idx = _CHOSEONG_INDEX[onset_jamo]
    v_idx = _JUNGSEONG_INDEX[nucleus_jamo]
    t_idx = _JONGSEONG_INDEX[coda_jamo] if coda_jamo is not None else 0
    return chr(_HANGUL_BASE + l_idx * 588 + v_idx * 28 + t_idx)


# ---------------------------------------------------------------------------
# 토큰 그루핑: K-SAMPA 시퀀스 → 음절 단위 (onset?, nucleus, coda?) 리스트
# ---------------------------------------------------------------------------


def _group_syllables(
    tokens: list[str],
) -> list[tuple[str | None, str, str | None]]:
    """K-SAMPA 토큰 리스트를 음절 트리플 리스트로 그루핑.

    각 트리플: (onset K-SAMPA | None, nucleus K-SAMPA, coda K-SAMPA | None).
    nucleus 없는 토큰(orphan 자음만)은 가장 가까운 음절 coda 또는 다음 음절
    onset으로 흡수. 입력이 모음 없이 자음만이면 빈 리스트 반환.

    알고리즘 흐름:
      1. 모음 위치를 모두 식별 (음절 핵).
      2. 인접 모음 사이의 자음 구간 → 마지막 자음은 다음 모음 onset, 그 앞은
         이전 모음의 coda 후보. 한국어 단일 coda 가정.
      3. 자음이 2개 이상이면 첫 자음 = 이전 음절 coda, 둘째 = 다음 음절 onset.
         자음이 3개 이상이면 가운데 자음은 보존 불가 → 일단 첫 자음만 coda로 채택.
      4. 모음 전 첫 구간 자음(모음 이전에 자음이 1개): 그 모음의 onset.
      5. 마지막 모음 이후 남은 자음 1개는 그 음절 coda.
    """
    if not tokens:
        return []

    # Step 1: vowel positions
    vowel_positions: list[int] = [i for i, t in enumerate(tokens) if _is_vowel(t)]
    if not vowel_positions:
        # No vowel — 한글 음절 생성 불가. 빈 리스트.
        return []

    syllables: list[tuple[str | None, str, str | None]] = []
    # idx of token consumed up to (exclusive). i.e. tokens[:cursor] already
    # accounted for as part of previous syllables.
    cursor = 0

    for vi_idx, vi in enumerate(vowel_positions):
        # 자음 구간: cursor..vi (exclusive of vi). 그 중 onset/coda 분리.
        between = tokens[cursor:vi]

        # 이 모음의 onset 결정.
        onset_tok: str | None
        if not between:
            onset_tok = None
        else:
            # 첫 모음이면 between 전부가 첫 음절 onset 후보.
            # 두 번째 이후 모음이면 between의 마지막 자음은 onset, 그 앞은
            # 직전 음절 coda. 단, "ng"는 onset 불가 → 항상 coda로 강제.
            if vi_idx == 0:
                # 첫 음절: between 자음이 여러 개면 마지막을 onset으로 채택
                # (전형적 케이스: 첫 음절 모음으로 시작 → between 비어있음).
                # 자음이 여러 개인데 첫 모음 앞 → 한국어 음절 구조 위배지만
                # 방어적으로 마지막 자음만 onset.
                last = between[-1]
                onset_tok = last if last not in _CODA_ONLY_KSAMPA else None
            else:
                # 직전 음절(`syllables[-1]`)의 coda를 between에서 분리.
                # between[-1]은 현재 모음 onset. 단, "ng"는 onset 불가.
                if between[-1] in _CODA_ONLY_KSAMPA:
                    # ng 같은 coda-only 자음이 onset 자리 — 직전 음절 coda로
                    # 흡수하고 onset은 None.
                    coda_for_prev_candidates = between
                    onset_tok = None
                else:
                    coda_for_prev_candidates = between[:-1]
                    onset_tok = between[-1]

                # 직전 음절에 coda 부착: coda는 1개만. 여러 개면 첫 자음만 채택
                # (한국어 단일 coda 규범).
                if coda_for_prev_candidates:
                    prev = syllables[-1]
                    prev_onset, prev_nucleus, prev_coda = prev
                    # 직전 음절에 이미 coda가 있으면 새로 덮어쓰지 않음
                    # (희박한 케이스; ASR 잡음 방어).
                    if prev_coda is None:
                        # coda_for_prev_candidates의 첫 자음을 coda로 채택.
                        # 자음 클러스터 처리: K-SAMPA가 nn+nn 처럼 같은 자음 중복이
                        # 흔하다(긴 자음 표기). 그 경우 첫 자음만 coda.
                        prev_coda = coda_for_prev_candidates[0]
                        syllables[-1] = (prev_onset, prev_nucleus, prev_coda)

        nucleus_tok = tokens[vi]
        # coda는 다음 모음 처리 시 부착되므로 일단 None으로 push.
        syllables.append((onset_tok, nucleus_tok, None))
        cursor = vi + 1

    # 마지막 모음 이후 남은 자음 → 마지막 음절 coda.
    tail = tokens[cursor:]
    if tail and syllables:
        prev_onset, prev_nucleus, prev_coda = syllables[-1]
        if prev_coda is None:
            syllables[-1] = (prev_onset, prev_nucleus, tail[0])

    return syllables


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def ksampa_to_hangul(
    tokens: list[str],
    timestamps: list[PhonemeTimestamp] | None = None,
) -> str:
    """K-SAMPA 음소 시퀀스를 한글 surface form 문자열로 재구성.

    Parameters
    ----------
    tokens:
        K-SAMPA 음소 리스트 (wav2vec2 ASR 출력 또는 ``hangul_to_ksampa``의 산출).
    timestamps:
        각 토큰의 시간 정보. 현 구현은 인접성 기반 보조 결정에만 사용 가능하며,
        ``None``일 때도 휴리스틱만으로 동작. 향후 자음 클러스터 모호성 해결에
        활용 예정.

    Returns
    -------
    str
        한글 음절 문자열. 모음이 없는 입력은 빈 문자열 반환.

    Notes
    -----
    음운규칙은 적용하지 않는다. 입력 K-SAMPA가 이미 음운규칙 적용된 surface
    라고 가정하므로, ``hangul_to_ksampa("국물")``의 출력을 그대로 넣으면
    "국물"이 아니라 "궁물"(원본 발음형)이 복원된다.
    """
    # timestamps는 현재 미사용이지만 시그니처에 보존(WS6 회귀 분석 / 향후
    # 자음 클러스터 모호성 보조).
    del timestamps

    if not tokens:
        return ""

    syllables = _group_syllables(tokens)
    out_chars: list[str] = []
    for onset_tok, nucleus_tok, coda_tok in syllables:
        onset_jamo = _ONSET_PREFERRED[onset_tok] if onset_tok is not None else None
        nucleus_jamo = _NUCLEUS_PREFERRED[nucleus_tok]
        coda_jamo = _CODA_PREFERRED[coda_tok] if coda_tok is not None else None
        out_chars.append(_compose_syllable(onset_jamo, nucleus_jamo, coda_jamo))

    return "".join(out_chars)


def ksampa_to_hangul_candidates(
    tokens: list[str],
    timestamps: list[PhonemeTimestamp] | None = None,
    top_k: int = 3,
) -> list[str]:
    """모호 K-SAMPA(NUCLEUS ``ee``/``we``, CODA 7-종성 등)에 대한 다중 후보.

    Parameters
    ----------
    tokens:
        K-SAMPA 음소 리스트.
    timestamps:
        현 구현은 미사용(시그니처 호환).
    top_k:
        반환할 최대 후보 개수. 1이면 ``[ksampa_to_hangul(tokens)]``와 동일.

    Returns
    -------
    list[str]
        가능한 한글 surface 후보들. 첫 번째는 ``ksampa_to_hangul``와 동일한
        preferred form. NUCLEUS/CODA 모호성을 카르테시안 곱으로 전개하지만
        ``top_k`` 개까지만 반환(폭주 방지).

    Notes
    -----
    WS6 round-trip 회귀 분석에서 ``hangul_to_ksampa(orig)`` → 후보들 중 ``orig``
    가 포함되는지 확인하는 용도. 대부분 일반 발음형은 단일 후보로 결정되므로
    ``len(candidates) == 1``인 경우가 흔하다.
    """
    del timestamps

    if not tokens:
        return []
    if top_k < 1:
        return []

    syllables = _group_syllables(tokens)
    if not syllables:
        return []

    # 각 음절에 대해 가능한 (onset, nucleus, coda) 자모 조합 enumerate.
    # 폭주를 막기 위해 음절별 후보 수를 제한.
    per_syllable_options: list[list[tuple[str | None, str, str | None]]] = []
    for onset_tok, nucleus_tok, coda_tok in syllables:
        onset_options: list[str | None] = (
            [_ONSET_PREFERRED[onset_tok]] if onset_tok is not None else [None]
        )
        nucleus_options: list[str] = _NUCLEUS_CANDIDATES.get(
            nucleus_tok, [_NUCLEUS_PREFERRED[nucleus_tok]]
        )
        coda_options: list[str | None] = (
            _CODA_CANDIDATES.get(coda_tok, [_CODA_PREFERRED[coda_tok]])
            if coda_tok is not None
            else [None]
        )
        per_syllable: list[tuple[str | None, str, str | None]] = []
        for o in onset_options:
            for v in nucleus_options:
                for c in coda_options:
                    per_syllable.append((o, v, c))
        per_syllable_options.append(per_syllable)

    # 후보 카르테시안 곱을 top_k까지만 펼침. preferred form이 항상 첫 번째.
    candidates: list[str] = []
    seen: set[str] = set()

    def _emit(idx: int, current: list[tuple[str | None, str, str | None]]) -> bool:
        """DFS, returns True if top_k reached and search should stop."""
        if len(candidates) >= top_k:
            return True
        if idx == len(per_syllable_options):
            chars: list[str] = []
            for onset_jamo, nucleus_jamo, coda_jamo in current:
                chars.append(_compose_syllable(onset_jamo, nucleus_jamo, coda_jamo))
            word = "".join(chars)
            if word not in seen:
                seen.add(word)
                candidates.append(word)
            return len(candidates) >= top_k

        for opt in per_syllable_options[idx]:
            current.append(opt)
            stop = _emit(idx + 1, current)
            current.pop()
            if stop:
                return True
        return False

    _emit(0, [])
    return candidates


# ---------------------------------------------------------------------------
# K-SAMPA → 호환 자모 (compatibility jamo, U+3131…U+3163) 단일 토큰 변환
# ---------------------------------------------------------------------------
#
# ``PhonemeResult.canonical`` / ``PhonemeResult.realized`` 표시용.
# K-SAMPA 토큰 1개를 학습자가 읽을 수 있는 compat 자모 1글자로 변환한다.
# 음절을 구성하지 않는 단독 자모이므로, 초성·중성·종성 구분 없이
# 대표 compat 자모 1개로 결정 (표시 근사; 정보는 이미 단일 토큰으로 손실).
#
# 구현 전략:
#   1. 연접 자모(U+1100 / U+1161 / U+11A8 범위) → compat 자모(U+3131…)
#      변환을 unicodedata 이름 매칭으로 자동 생성 (_CONJOINING_TO_COMPAT).
#   2. _ONSET_PREFERRED / _NUCLEUS_PREFERRED / _CODA_PREFERRED 테이블의
#      대표 연접 자모를 거쳐 compat 자모로 매핑 (_KSAMPA_TO_JAMO).
#      → 추가 하드코딩 없이 preferred 테이블과 단일 진실 공급원 유지.

import unicodedata as _ud


def _build_conjoining_to_compat() -> dict[str, str]:
    """연접 자모(이름 기반) → compat 자모 역방향 맵."""
    compat_by_name: dict[str, str] = {}
    for cp in range(0x3131, 0x3164):
        ch = chr(cp)
        name = _ud.name(ch, None)
        if name:
            short = name.replace("HANGUL LETTER ", "")
            compat_by_name[short] = ch

    result: dict[str, str] = {}
    # 초성 (CHOSEONG)
    for cp in range(0x1100, 0x1113):
        ch = chr(cp)
        name = _ud.name(ch, None)
        if name:
            short = name.replace("HANGUL CHOSEONG ", "")
            if short in compat_by_name:
                result[ch] = compat_by_name[short]
    # 중성 (JUNGSEONG)
    for cp in range(0x1161, 0x1176):
        ch = chr(cp)
        name = _ud.name(ch, None)
        if name:
            short = name.replace("HANGUL JUNGSEONG ", "")
            if short in compat_by_name:
                result[ch] = compat_by_name[short]
    # 종성 (JONGSEONG)
    for cp in range(0x11A8, 0x11C3):
        ch = chr(cp)
        name = _ud.name(ch, None)
        if name:
            short = name.replace("HANGUL JONGSEONG ", "")
            if short in compat_by_name:
                result[ch] = compat_by_name[short]
    return result


_CONJOINING_TO_COMPAT: dict[str, str] = _build_conjoining_to_compat()


def _build_ksampa_to_jamo() -> dict[str, str]:
    """preferred 테이블 기반 K-SAMPA → compat 자모 맵."""
    out: dict[str, str] = {}
    # 자음 — onset preferred 우선 (display에서 위치 무관하게 단독 표기)
    for ksampa, conjoining in _ONSET_PREFERRED.items():
        compat = _CONJOINING_TO_COMPAT.get(conjoining)
        if compat:
            out[ksampa] = compat
    # coda-only 토큰 (ng 등 onset에 없는 것)
    for ksampa, conjoining in _CODA_PREFERRED.items():
        if ksampa not in out:
            compat = _CONJOINING_TO_COMPAT.get(conjoining)
            if compat:
                out[ksampa] = compat
    # 모음 — nucleus preferred
    for ksampa, conjoining in _NUCLEUS_PREFERRED.items():
        if ksampa not in out:
            compat = _CONJOINING_TO_COMPAT.get(conjoining)
            if compat:
                out[ksampa] = compat
    return out


_KSAMPA_TO_JAMO: dict[str, str] = _build_ksampa_to_jamo()


def ksampa_to_jamo(token: str) -> str:
    """K-SAMPA 토큰 1개를 호환 자모(compat jamo) 1글자로 변환.

    학습자에게 표시할 ``PhonemeResult.canonical`` / ``.realized`` 값을
    K-SAMPA 코드 대신 읽을 수 있는 한글 자모로 반환하기 위한 헬퍼.

    Parameters
    ----------
    token:
        K-SAMPA 토큰 (예: ``"c0"``, ``"oo"``, ``"mm"``).
        빈 문자열 또는 미지 토큰은 원본 그대로 반환 (방어적 처리).

    Returns
    -------
    str
        대응하는 호환 자모 1글자 (예: ``"ㅈ"``, ``"ㅗ"``, ``"ㅁ"``).
        미지 토큰이면 ``token`` 자체를 반환.

    Examples
    --------
    >>> ksampa_to_jamo("c0")
    'ㅈ'
    >>> ksampa_to_jamo("oo")
    'ㅗ'
    >>> ksampa_to_jamo("mm")
    'ㅁ'
    >>> ksampa_to_jamo("wv")
    'ㅝ'
    >>> ksampa_to_jamo("UNKNOWN")
    'UNKNOWN'
    """
    if not token:
        return token
    return _KSAMPA_TO_JAMO.get(token, token)


__all__ = ["ksampa_to_hangul", "ksampa_to_hangul_candidates", "ksampa_to_jamo"]
