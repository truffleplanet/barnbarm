"""Unit tests for ``app.core.weaknesses`` and prompt injection.

Coverage:
  * ``extract_user_weaknesses`` — empty / single / multi / unknown signatures
  * ``display_l1`` — NationalCode vs. short-name input variants
  * ``build_system_message`` — block presence, ordering, L1 line gating
"""

from __future__ import annotations

import pytest

from app.core.prompt import (
    SYSTEM_PROMPT_BASE,
    build_system_message,
)
from app.core.weaknesses import (
    WeakSignature,
    display_l1,
    extract_user_weaknesses,
)


# ---------- extract_user_weaknesses ----------


def test_extract_returns_empty_for_none_input() -> None:
    assert extract_user_weaknesses(None) == []


def test_extract_returns_empty_for_empty_list() -> None:
    assert extract_user_weaknesses([]) == []


def test_extract_returns_empty_when_no_l1_signature_fires() -> None:
    # All-correct word — phonemeResults present but no l1Signature anywhere.
    word_results = [
        {
            "original": "안녕",
            "standardPronunciation": "안녕",
            "userPronunciation": "안녕",
            "isCorrect": True,
            "feedback": [],
            "phonemeResults": [
                {"canonical": "ㅇ", "realized": "ㅇ", "isCorrect": True, "syllableIndex": 0},
            ],
        }
    ]
    assert extract_user_weaknesses(word_results) == []


def test_extract_picks_single_signature_from_phoneme() -> None:
    word_results = [
        {
            "original": "별",
            "isCorrect": False,
            "feedback": [],
            "phonemeResults": [
                {
                    "canonical": "ㄹ",
                    "realized": None,
                    "isCorrect": False,
                    "syllableIndex": 0,
                    "errorForm": "OMISSION",
                    "l1Signature": "VI_CODA_LIQUID_LOSS",
                }
            ],
        }
    ]
    out = extract_user_weaknesses(word_results)
    assert len(out) == 1
    assert out[0].l1_signature == "VI_CODA_LIQUID_LOSS"
    assert out[0].label == "종성 ㄹ"
    assert out[0].frequency == 1
    assert "달" in out[0].hint_words


def test_extract_picks_signature_from_feedback_too() -> None:
    # The feedback[].l1Signature path is the legacy / WS3 contract source.
    word_results = [
        {
            "original": "빵",
            "isCorrect": False,
            "feedback": [
                {
                    "type": "경음 발음",
                    "content": "ㅃ를 더 강하게 내보세요.",
                    "l1Signature": "VI_TENSE_CONSONANT_FAILURE",
                }
            ],
            "phonemeResults": [],
        }
    ]
    out = extract_user_weaknesses(word_results)
    assert len(out) == 1
    assert out[0].l1_signature == "VI_TENSE_CONSONANT_FAILURE"


def test_extract_dedupes_when_feedback_and_phoneme_agree() -> None:
    # Same signature surfaces in both feedback[] and phonemeResults[] — should
    # count once per word, not twice.
    word_results = [
        {
            "original": "꿀",
            "isCorrect": False,
            "feedback": [{"l1Signature": "VI_TENSE_CONSONANT_FAILURE"}],
            "phonemeResults": [
                {
                    "canonical": "ㄲ",
                    "realized": "ㄱ",
                    "isCorrect": False,
                    "syllableIndex": 0,
                    "l1Signature": "VI_TENSE_CONSONANT_FAILURE",
                }
            ],
        }
    ]
    out = extract_user_weaknesses(word_results)
    assert len(out) == 1
    assert out[0].frequency == 1


def test_extract_counts_across_multiple_words() -> None:
    word_results = [
        {
            "original": "빵",
            "feedback": [],
            "phonemeResults": [{
                "canonical": "ㅃ", "realized": "ㅂ", "isCorrect": False,
                "syllableIndex": 0, "l1Signature": "VI_TENSE_CONSONANT_FAILURE",
            }],
        },
        {
            "original": "꿀",
            "feedback": [],
            "phonemeResults": [{
                "canonical": "ㄲ", "realized": "ㄱ", "isCorrect": False,
                "syllableIndex": 0, "l1Signature": "VI_TENSE_CONSONANT_FAILURE",
            }],
        },
    ]
    out = extract_user_weaknesses(word_results)
    assert len(out) == 1
    assert out[0].frequency == 2


def test_extract_sorts_by_frequency_then_enum_order() -> None:
    # Two signatures: one fires twice, one once. Top-K=2 returns both, in
    # frequency-desc order.
    word_results = [
        {
            "phonemeResults": [
                {"canonical": "ㄲ", "isCorrect": False, "syllableIndex": 0,
                 "l1Signature": "VI_TENSE_CONSONANT_FAILURE"},
            ],
        },
        {
            "phonemeResults": [
                {"canonical": "ㄲ", "isCorrect": False, "syllableIndex": 0,
                 "l1Signature": "VI_TENSE_CONSONANT_FAILURE"},
            ],
        },
        {
            "phonemeResults": [
                {"canonical": "ㄹ", "isCorrect": False, "syllableIndex": 0,
                 "l1Signature": "VI_CODA_LIQUID_LOSS"},
            ],
        },
    ]
    out = extract_user_weaknesses(word_results, top_k=2)
    assert [w.l1_signature for w in out] == [
        "VI_TENSE_CONSONANT_FAILURE",
        "VI_CODA_LIQUID_LOSS",
    ]
    assert [w.frequency for w in out] == [2, 1]


def test_extract_top_k_truncates() -> None:
    word_results = [
        {"phonemeResults": [{
            "canonical": "ㅃ", "isCorrect": False, "syllableIndex": 0,
            "l1Signature": "VI_TENSE_CONSONANT_FAILURE",
        }]},
        {"phonemeResults": [{
            "canonical": "ㄹ", "isCorrect": False, "syllableIndex": 0,
            "l1Signature": "VI_CODA_LIQUID_LOSS",
        }]},
        {"phonemeResults": [{
            "canonical": "ㅏ", "isCorrect": False, "syllableIndex": 0,
            "l1Signature": "VI_VOWEL_BACK_MERGER",
        }]},
    ]
    out = extract_user_weaknesses(word_results, top_k=2)
    assert len(out) == 2


def test_extract_skips_unknown_signature() -> None:
    word_results = [
        {"phonemeResults": [{
            "canonical": "x", "isCorrect": False, "syllableIndex": 0,
            "l1Signature": "MADE_UP_NEW_SIGNATURE",
        }]},
        {"phonemeResults": [{
            "canonical": "ㄹ", "isCorrect": False, "syllableIndex": 0,
            "l1Signature": "VI_CODA_LIQUID_LOSS",
        }]},
    ]
    out = extract_user_weaknesses(word_results)
    assert len(out) == 1
    assert out[0].l1_signature == "VI_CODA_LIQUID_LOSS"


def test_extract_tolerates_malformed_entries() -> None:
    # Strings / numbers / Nones inside the list shouldn't crash; bad keys are
    # silently skipped.
    word_results = [
        None,  # type: ignore[list-item]
        "not a dict",  # type: ignore[list-item]
        {"feedback": "not a list", "phonemeResults": None},
        {"phonemeResults": [{
            "canonical": "ㄹ", "isCorrect": False, "syllableIndex": 0,
            "l1Signature": "VI_CODA_LIQUID_LOSS",
        }]},
    ]
    out = extract_user_weaknesses(word_results)  # type: ignore[arg-type]
    assert len(out) == 1
    assert out[0].l1_signature == "VI_CODA_LIQUID_LOSS"


# ---------- display_l1 ----------


@pytest.mark.parametrize(
    "code,expected",
    [
        ("VIETNAM", "베트남어"),
        ("CHINA", "중국어"),
        ("JAPAN", "일본어"),
        ("VI", "베트남어"),
        ("zh", "중국어"),
        ("Ja", "일본어"),
        (None, None),
        ("", None),
        ("KOREA", None),
        ("XX", None),
    ],
)
def test_display_l1(code: str | None, expected: str | None) -> None:
    assert display_l1(code) == expected


# ---------- build_system_message ----------


def test_build_system_message_empty_falls_back_to_base() -> None:
    msg = build_system_message()
    assert msg["role"] == "system"
    assert msg["content"] == SYSTEM_PROMPT_BASE


def test_build_system_message_empty_weaknesses_with_l1_still_falls_back() -> None:
    # L1 alone (no weaknesses) is not useful — the LLM gets no signal to act on.
    msg = build_system_message(weaknesses=[], l1_display="베트남어")
    assert msg["content"] == SYSTEM_PROMPT_BASE


def test_build_system_message_injects_weakness_block() -> None:
    weak = [
        WeakSignature(
            l1_signature="VI_CODA_LIQUID_LOSS",
            label="종성 ㄹ",
            frequency=2,
            hint_words=["달", "물", "겨울"],
        ),
    ]
    msg = build_system_message(weaknesses=weak, l1_display="베트남어")
    content = msg["content"]
    assert content.startswith(SYSTEM_PROMPT_BASE)
    assert "[학습자 정보]" in content
    assert "베트남어" in content
    assert "종성 ㄹ" in content
    assert "VI_CODA_LIQUID_LOSS" in content
    assert "달" in content and "물" in content
    # 추가 지시도 포함되어야 — LLM 이 다음 질문에 약점 단어를 자연스럽게 녹이도록.
    assert "[지시 추가]" in content
    assert "next_question" in content


def test_build_system_message_without_l1_still_injects_weakness() -> None:
    weak = [
        WeakSignature(
            l1_signature="ZH_LARYNGEAL_3WAY_CONFUSION",
            label="평·경·격 구분",
            frequency=1,
            hint_words=["가구", "카구", "까구"],
        ),
    ]
    msg = build_system_message(weaknesses=weak, l1_display=None)
    content = msg["content"]
    assert "[학습자 정보]" in content
    assert "평·경·격 구분" in content
    # L1 라인은 빠져야.
    assert "모국어" not in content


def test_build_system_message_no_hint_words_omits_example_inline() -> None:
    weak = [
        WeakSignature(
            l1_signature="X_FAKE",
            label="가짜 라벨",
            frequency=1,
            hint_words=[],
        ),
    ]
    msg = build_system_message(weaknesses=weak)
    assert "가짜 라벨" in msg["content"]
    # 빈 hint_words 면 "예:" 줄 자체가 안 붙어야.
    assert "예: " not in msg["content"]
