from __future__ import annotations

import pytest
from bareun_tts.eval_schemas import PronunciationVariant, TTSTestCase, TTSTestSuite
from pydantic import ValidationError


def _variant(pron: str, seq: str, principal: bool = True, basis: str | None = None):
    return PronunciationVariant(
        pronunciation=pron,
        phoneme_seq=seq,
        is_principal=principal,
        legal_basis=basis,
    )


def test_valid_case_round_trip():
    case = TTSTestCase(
        case_id="bium-001",
        text="국물",
        tier="word",
        variants=[_variant("궁물", "ㄱㅜㅇ ㅁㅜㄹ")],
        applied_rule_ids=["표준-제18항"],
        oov_categories=[],
        is_oov=False,
        priority="P0",
        notes="ㄱ + ㅁ → ㅇ + ㅁ",
    )
    suite = TTSTestSuite(name="smoke", cases=[case])

    dumped = suite.model_dump()
    restored = TTSTestSuite.model_validate(dumped)
    assert restored.cases[0].case_id == "bium-001"
    assert restored.cases[0].variants[0].is_principal is True


def test_unknown_rule_id_rejected():
    with pytest.raises(ValidationError, match="unknown rule_id"):
        TTSTestCase(
            case_id="x-001",
            text="테스트",
            tier="word",
            variants=[_variant("테스트", "ㅌㅔ ㅅㅡ ㅌㅡ")],
            applied_rule_ids=["표준-제99항"],
            oov_categories=[],
            is_oov=False,
            priority="P0",
        )


def test_unknown_oov_category_rejected():
    with pytest.raises(ValidationError, match="unknown oov category"):
        TTSTestCase(
            case_id="x-002",
            text="Wi-Fi",
            tier="word",
            variants=[_variant("와이파이", "ㅇㅘ ㅇㅣ ㅍㅏ ㅇㅣ")],
            applied_rule_ids=[],
            oov_categories=["oov-notreal"],
            is_oov=True,
            priority="P1",
        )


def test_is_oov_flag_must_match_categories():
    with pytest.raises(ValidationError, match="is_oov"):
        TTSTestCase(
            case_id="x-003",
            text="Wi-Fi",
            tier="word",
            variants=[_variant("와이파이", "ㅇㅘ ㅇㅣ ㅍㅏ ㅇㅣ")],
            applied_rule_ids=[],
            oov_categories=["oov-외래어"],
            is_oov=False,
            priority="P1",
        )


def test_exactly_one_principal_required():
    with pytest.raises(ValidationError, match="is_principal"):
        TTSTestCase(
            case_id="x-004",
            text="의견란",
            tier="word",
            variants=[
                _variant("의결란", "ㅇㅢ ㄱㅕㄹ ㄹㅏㄴ", principal=True),
                _variant("의견난", "ㅇㅢ ㄱㅕㄴ ㄴㅏㄴ", principal=True),
            ],
            applied_rule_ids=["표준-제20항"],
            oov_categories=[],
            is_oov=False,
            priority="P1",
        )


def test_case_must_reference_rule_or_oov():
    with pytest.raises(ValidationError, match="at least one"):
        TTSTestCase(
            case_id="x-005",
            text="사과",
            tier="word",
            variants=[_variant("사과", "ㅅㅏ ㄱㅘ")],
            applied_rule_ids=[],
            oov_categories=[],
            is_oov=False,
            priority="P2",
        )


def test_duplicate_case_ids_rejected():
    case_kwargs: dict = dict(
        text="국물",
        tier="word",
        variants=[_variant("궁물", "ㄱㅜㅇ ㅁㅜㄹ")],
        applied_rule_ids=["표준-제18항"],
        oov_categories=[],
        is_oov=False,
        priority="P0",
    )
    with pytest.raises(ValidationError, match="duplicate case_id"):
        TTSTestSuite(
            name="dup",
            cases=[
                TTSTestCase(case_id="same", **case_kwargs),
                TTSTestCase(case_id="same", **case_kwargs),
            ],
        )
