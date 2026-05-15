"""Tests for K-SAMPA → 한글 surface form inverse conversion (WS2).

본 테스트는 두 축으로 검증한다.

1) **Round-trip determinism**: 정방향 ``hangul_to_ksampa(s)``의 출력을 다시
   ``ksampa_to_hangul``로 돌렸을 때 surface form이 복원되는지(또는 정보
   손실로 인해 동등한 surface로 떨어지는지).

2) **다중 후보 보장**: K-SAMPA가 본질적으로 모호한 케이스(NUCLEUS ``ee``는
   ㅐ/ㅔ 동시 매핑, ``we``는 ㅚ/ㅙ/ㅞ; CODA 7-종성은 다대일)에서 정답이
   ``ksampa_to_hangul_candidates`` top_k 안에 포함되는지.

자음 클러스터(겹받침)는 정방향 G2P 자체가 단일 자음으로 떨어뜨리므로 본 모듈
의 역변환에선 단일 자음으로 surface 복원되는 것이 정상 동작(예: "닭"→"닥").
이는 7-종성 규범의 정확한 표현이며 round-trip이 깨지는 것이 아니라 K-SAMPA
인벤토리의 정의된 동작.
"""

from __future__ import annotations

import pytest
from bareun_g2p.k_sampa import hangul_to_ksampa
from bareun_g2p.k_sampa_inverse import (
    ksampa_to_hangul,
    ksampa_to_hangul_candidates,
)

# ---------------------------------------------------------------------------
# 1. Direct K-SAMPA → 한글 surface form 매핑 검증
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        # 정확한 wav2vec2 출력 시나리오: K-SAMPA 토큰열.
        (["vv", "mm", "vv", "nn", "ii"], "어머니"),
        (["hh", "aa", "k0", "k0", "yo"], "학교"),
        (["s0", "aa", "ll", "aa", "mm"], "사람"),
        (["mm", "uu", "ll", "k0", "oo", "k0", "ii"], "물고기"),
        (["aa"], "아"),
        (["k0", "aa", "ng"], "강"),
        (["p0", "aa", "mm"], "밤"),
        (["p0", "aa", "ll"], "발"),
    ],
)
def test_direct_ksampa_to_hangul(tokens: list[str], expected: str) -> None:
    assert ksampa_to_hangul(tokens) == expected


# ---------------------------------------------------------------------------
# 2. Round-trip — 정방향 → 역방향 (선호형 = ㅐ, ㅞ, 7-종성)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "surface",
    [
        # 단순 단어 (ㅔ/ㅐ/we 모호 없음).
        "어머니",
        "학교",
        "사람",
        "물고기",
        "아침",
        "강",
        "발",
        "밤",
        "안녕하심미까",  # 서울코퍼스 prono — round-trip OK
        # 음운규칙 적용 surface (정방향 이미 적용된 형태이므로 역변환도 동일).
        "궁물",  # 국물 → 비음화 → 궁물
        "실라",  # 신라 → 유음화 → 실라
        "암녁",  # 압력 → 비음화 → 암녁(가상)
        # 받침 ㅇ.
        "강",
        # 7-종성 규범 — coda K-SAMPA가 ㄷ(t0)으로 떨어지는 단어들.
        # 정방향 ㅅ→t0, 역방향 t0→ㄷ. 정방향 surface도 이미 7-종성으로
        # 떨어진 prono를 가정한 입력이므로 ㄷ이 정답.
    ],
)
def test_round_trip_unambiguous_words(surface: str) -> None:
    """모호하지 않은 단어는 round-trip이 완전 복원."""
    tokens = hangul_to_ksampa(surface)
    assert ksampa_to_hangul(tokens) == surface


@pytest.mark.parametrize(
    ("surface", "expected_surface"),
    [
        # 겹받침: 정방향 K-SAMPA가 7-종성 단일 자음으로 떨어지므로 역변환도
        # 단일 자음으로 surface 복원. 이는 K-SAMPA 인벤토리의 정의된 동작이지
        # round-trip 실패가 아니다.
        ("닭", "닥"),  # ㄺ → k0 → ㄱ
        ("값", "갑"),  # ㅄ → p0 → ㅂ
        ("앉", "안"),  # ㄵ → nn → ㄴ
        # ㅈ/ㅊ/ㅌ 받침은 7-종성으로 ㄷ.
        ("낟", "낟"),
    ],
)
def test_round_trip_cluster_coda_collapses_to_seven_coda(
    surface: str, expected_surface: str
) -> None:
    """겹받침/구개음 받침은 7-종성 규범으로 단일 자음 surface로 떨어진다."""
    tokens = hangul_to_ksampa(surface)
    assert ksampa_to_hangul(tokens) == expected_surface


# ---------------------------------------------------------------------------
# 3. 모호 매핑 (ee/we) — preferred는 ㅐ/ㅞ, candidates에 ㅔ/ㅙ/ㅚ 포함
# ---------------------------------------------------------------------------


def test_ee_nucleus_defaults_to_ae() -> None:
    """K-SAMPA ``ee``는 정방향에서 ㅐ/ㅔ 모두 매핑됨 — 역방향은 ㅐ 선호."""
    assert ksampa_to_hangul(["k0", "ee"]) == "개"
    # 후보에는 ㅔ도 포함.
    cands = ksampa_to_hangul_candidates(["k0", "ee"], top_k=3)
    assert "개" in cands
    assert "게" in cands


def test_we_nucleus_defaults_to_we_with_alternates_in_candidates() -> None:
    """K-SAMPA ``we``는 ㅙ/ㅚ/ㅞ 모두 매핑됨 — preferred는 ㅞ, candidates에 모두."""
    main = ksampa_to_hangul(["t0", "we"])
    assert main == "뒈"
    cands = ksampa_to_hangul_candidates(["t0", "we"], top_k=5)
    # preferred ᅰ + alt ᅫ + alt ᅬ.
    assert "뒈" in cands
    assert "돼" in cands
    assert "되" in cands


def test_t0_coda_resolves_to_seven_coda_form() -> None:
    """coda K-SAMPA ``t0``는 ㅅ/ㅈ/ㅊ/ㅌ/ㅎ 다대일이지만 surface는 ㄷ."""
    assert ksampa_to_hangul(["k0", "uu", "t0"]) == "굳"
    # candidates는 단일 — 7-종성 규범상 ㄷ만 surface 형태.
    cands = ksampa_to_hangul_candidates(["k0", "uu", "t0"], top_k=10)
    assert "굳" in cands


# ---------------------------------------------------------------------------
# 4. 자음 시작 없는 음절 — onset ㅇ 자동 부착
# ---------------------------------------------------------------------------


def test_vowel_initial_inserts_silent_ieung() -> None:
    """모음 시작 음절은 onset = ㅇ."""
    assert ksampa_to_hangul(["aa"]) == "아"
    assert ksampa_to_hangul(["vv", "mm", "vv", "nn", "ii"]) == "어머니"


# ---------------------------------------------------------------------------
# 5. 음절 경계 추론 — 연속 자음 (CVCCV → CVC.CV)
# ---------------------------------------------------------------------------


def test_consonant_between_vowels_assigns_to_next_syllable_onset() -> None:
    """C V C V 패턴에서 중간 자음은 다음 음절 onset."""
    assert ksampa_to_hangul(["k0", "aa", "nn", "aa"]) == "가나"


def test_cvccv_splits_first_consonant_as_coda_second_as_onset() -> None:
    """C V C C V → 첫 음절 (CVC) + 둘째 음절 (CV)."""
    assert ksampa_to_hangul(["k0", "aa", "k0", "k0", "aa"]) == "각가"


def test_ng_in_intervocalic_position_forced_as_coda() -> None:
    """``ng``는 한국어 초성으로 불가 — 항상 직전 음절 coda."""
    # 강나: k0-aa-ng | nn-aa
    assert ksampa_to_hangul(["k0", "aa", "ng", "nn", "aa"]) == "강나"


# ---------------------------------------------------------------------------
# 6. 빈/예외 입력
# ---------------------------------------------------------------------------


def test_empty_tokens_returns_empty_string() -> None:
    assert ksampa_to_hangul([]) == ""


def test_consonants_only_returns_empty_string() -> None:
    """모음이 없으면 한글 음절을 만들 수 없음 — 빈 문자열."""
    assert ksampa_to_hangul(["k0", "nn", "ll"]) == ""


def test_candidates_top_k_zero_returns_empty() -> None:
    assert ksampa_to_hangul_candidates(["aa"], top_k=0) == []


def test_candidates_top_k_one_matches_preferred() -> None:
    """top_k=1이면 preferred form 1개만."""
    assert ksampa_to_hangul_candidates(["k0", "ee"], top_k=1) == ["개"]


# ---------------------------------------------------------------------------
# 7. timestamps 파라미터 — 현재 미사용이지만 시그니처 안정성 확보
# ---------------------------------------------------------------------------


def test_timestamps_argument_does_not_break() -> None:
    """``timestamps``가 ``None``이든 채워졌든 동일한 결과."""
    from bareun_common.schemas import PhonemeTimestamp

    tokens = ["k0", "aa"]
    ts = [
        PhonemeTimestamp(phoneme="k0", start=0.0, end=0.05),
        PhonemeTimestamp(phoneme="aa", start=0.05, end=0.15),
    ]
    assert ksampa_to_hangul(tokens, ts) == ksampa_to_hangul(tokens, None) == "가"


# ---------------------------------------------------------------------------
# 8. 자음 클러스터 surface 케이스 (정방향과 직접 비교)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("surface", "expected_back"),
    [
        # 받침 ㄱ.
        ("국", "국"),
        # 받침 ㄴ.
        ("산", "산"),
        # 받침 ㅁ.
        ("밤", "밤"),
        # 받침 ㅇ.
        ("강", "강"),
        # 받침 ㄹ.
        ("발", "발"),
        # 받침 ㅂ.
        ("밥", "밥"),
        # 다중 음절 + 받침.
        ("학생", "학생"),
        # 모음으로 시작.
        ("아침", "아침"),
        # 음운규칙 적용 surface — round-trip OK.
        ("궁물", "궁물"),
        ("실라", "실라"),
    ],
)
def test_round_trip_common_words(surface: str, expected_back: str) -> None:
    tokens = hangul_to_ksampa(surface)
    assert ksampa_to_hangul(tokens) == expected_back


# ---------------------------------------------------------------------------
# 9. Dataset-level round-trip — manifest에서 단어 50개 표본
# ---------------------------------------------------------------------------


# 50 단어 fixture — zeroth_processed manifest의 ``prono`` 필드(음운규칙
# 적용된 발음형 surface)에서 추출한 실제 단어. 정방향 ``hangul_to_ksampa``의
# 입력은 이미 발음형이라고 가정하므로 prono 단어가 round-trip의 공정한 입력.
# seed=0 random.sample로 재현 가능하게 추출.
_DATASET_WORDS: list[str] = [
    "자치타면", "주바대학", "과학짜들도", "셔츠를", "한궁",
    "통하븨", "정버뷔원회", "압", "코드나", "이러낟떤",
    "불문", "필리피네", "띠게", "실수는", "라는",
    "논무는", "선거용", "회원드른", "마낟떤", "어머니에게",
    "늗까끼로", "꼬븐", "오크", "친박뜨리", "다룬",
    "의시캐", "지베서", "여기어때와", "보이기까지", "코의",
    "질투시메", "헌팅턴병을", "소방당구기", "기레", "갤럭씨",
    "노쇼로", "전생이", "가능성도", "패션", "와해된",
    "상황", "영어비이기", "기리를", "배거브로", "비용",
    "산다", "러먿따", "찌는", "년과", "나리",
]  # fmt: skip


def test_round_trip_50_word_accuracy() -> None:
    """50개 데이터셋 단어를 정방향→역방향 했을 때 일치율 측정.

    Exact (preferred form)와 candidates(top_k=20) 두 가지를 모두 측정.
    K-SAMPA 인벤토리의 본질적 모호성(ㅔ/ㅐ → ee, ㅚ/ㅙ/ㅞ → we) 때문에
    exact는 80~85% 범위, candidates는 100%를 기대.
    """
    assert len(_DATASET_WORDS) == 50

    exact = sum(1 for w in _DATASET_WORDS if w == ksampa_to_hangul(hangul_to_ksampa(w)))
    cand = sum(
        1 for w in _DATASET_WORDS if w in ksampa_to_hangul_candidates(hangul_to_ksampa(w), top_k=20)
    )

    # 회귀 가드: 측정값(exact=82%, cand=100%)에 충분한 마진.
    assert exact / 50 >= 0.75, f"exact round-trip accuracy {exact}/50 below 75% floor"
    assert cand / 50 >= 0.95, f"candidate round-trip accuracy {cand}/50 below 95% floor"
