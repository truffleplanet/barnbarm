"""WS4 — consumer normalize/schema_version 단위 테스트.

핵심 invariant:
1. phoneme-level 필드(phonemeResults/notice)가 normalize 후에도 보존된다.
2. 레거시 페이로드(wordResults만)는 schemaVersion=1로 간주되고 그대로 통과.
3. 알 수 없는 필드(forward compat)도 떨어지지 않는다.
4. 페이로드 형식이 망가졌어도 데이터 손실 없이 원본을 보존한다.
"""

from __future__ import annotations

import pytest

from app.kafka.consumer import (
    CURRENT_SCHEMA_VERSION,
    LEGACY_SCHEMA_VERSION,
    _normalize_speech_result,
    _resolve_schema_version,
)


def _legacy_word_result() -> dict:
    return {
        "original": "어머니",
        "standardPronunciation": "어머니",
        "userPronunciation": "어무니",
        "isCorrect": False,
        "feedback": [{"type": "DISTORTION", "content": "두 번째 음절을 또렷이"}],
    }


def _phoneme_word_result() -> dict:
    """WS0이 정의한 신규 필드를 모두 포함한 word payload."""
    return {
        **_legacy_word_result(),
        "phonemeResults": [
            {
                "canonical": "ㅓ",
                "realized": "ㅜ",
                "isCorrect": False,
                "syllableIndex": 1,
                "errorForm": "SUBSTITUTION",
                "l1Signature": "ZH_VOWEL_HEIGHT_MISALIGN",
            },
            {
                "canonical": "ㅁ",
                "realized": "ㅁ",
                "isCorrect": True,
                "syllableIndex": 1,
                "errorForm": None,
                "l1Signature": None,
            },
        ],
        "notice": {"type": "reading_performance", "message": "다시 또렷이 읽어 보세요"},
    }


def test_resolve_schema_version_default_is_legacy():
    assert _resolve_schema_version({"jobId": "j1"}) == LEGACY_SCHEMA_VERSION


def test_resolve_schema_version_reads_int():
    assert _resolve_schema_version({"jobId": "j1", "schemaVersion": 2}) == 2


def test_resolve_schema_version_handles_invalid():
    # 망가진 값은 레거시로 처리(경고는 로그로).
    assert (
        _resolve_schema_version({"jobId": "j1", "schemaVersion": "abc"})
        == LEGACY_SCHEMA_VERSION
    )


def test_resolve_schema_version_future_preserved():
    # 알 수 없는 미래 버전이어도 그 숫자 그대로 보존(consumer는 통과시킴).
    assert _resolve_schema_version({"jobId": "j1", "schemaVersion": 99}) == 99


def test_resolve_schema_version_auto_promotes_when_phoneme_results_present():
    """speech-worker가 schemaVersion 키 없이도 phoneme-level을 보냈을 때
    consumer가 자동으로 v2로 승격(데이터 손실 방지)."""
    payload = {
        "jobId": "j1",
        "result": {
            "wordResults": [
                {
                    "original": "어머니",
                    "standardPronunciation": "어머니",
                    "userPronunciation": "어무니",
                    "isCorrect": False,
                    "feedback": [],
                    "phonemeResults": [],  # 빈 리스트여도 신규 필드의 존재 자체로 v2 신호
                }
            ]
        },
    }
    assert _resolve_schema_version(payload) == CURRENT_SCHEMA_VERSION


def test_resolve_schema_version_auto_promotes_when_notice_present():
    payload = {
        "jobId": "j1",
        "result": {
            "wordResults": [
                {
                    "original": "어머니",
                    "standardPronunciation": "어머니",
                    "userPronunciation": "어무니",
                    "isCorrect": False,
                    "feedback": [],
                    "notice": {"type": "reading_performance", "message": "or"},
                }
            ]
        },
    }
    assert _resolve_schema_version(payload) == CURRENT_SCHEMA_VERSION


def test_resolve_schema_version_auto_promotes_on_recognized_text():
    payload = {"jobId": "j1", "result": {"recognizedText": "어무니", "wordResults": []}}
    assert _resolve_schema_version(payload) == CURRENT_SCHEMA_VERSION


def test_normalize_preserves_legacy_word_results():
    speech_result = {"wordResults": [_legacy_word_result()]}
    out = _normalize_speech_result(speech_result)
    assert out["wordResults"][0]["original"] == "어머니"
    # 신규 필드는 None이라 exclude_none으로 키가 빠진 상태여야 함.
    assert "phonemeResults" not in out["wordResults"][0]
    assert "notice" not in out["wordResults"][0]


def test_normalize_preserves_phoneme_results():
    """schemaVersion=2 페이로드: phoneme-level 필드가 끝까지 보존되어야 함."""
    word = _phoneme_word_result()
    speech_result = {"wordResults": [word]}
    out = _normalize_speech_result(speech_result)

    normalized_word = out["wordResults"][0]
    assert normalized_word["phonemeResults"][0]["canonical"] == "ㅓ"
    assert normalized_word["phonemeResults"][0]["realized"] == "ㅜ"
    assert normalized_word["phonemeResults"][0]["errorForm"] == "SUBSTITUTION"
    assert normalized_word["phonemeResults"][0]["l1Signature"] == "ZH_VOWEL_HEIGHT_MISALIGN"
    # 정상 음소는 isCorrect=True여도 errorForm은 None — exclude_none으로 빠질 수 있음.
    assert normalized_word["phonemeResults"][1]["canonical"] == "ㅁ"
    assert normalized_word["phonemeResults"][1]["isCorrect"] is True
    # notice도 보존
    assert normalized_word["notice"]["type"] == "reading_performance"
    assert normalized_word["notice"]["message"] == "다시 또렷이 읽어 보세요"


def test_normalize_preserves_unknown_fields_forward_compat():
    """consumer가 Pydantic 스키마에 없는 미래 필드를 받아도 떨구지 않는다."""
    word = {**_phoneme_word_result(), "futureField": {"x": 1}}
    speech_result = {"wordResults": [word], "extraTopLevel": "preserve-me"}
    out = _normalize_speech_result(speech_result)
    # 알 수 없는 필드는 원본 dict에서 setdefault로 복원됨.
    assert out["wordResults"][0].get("futureField") == {"x": 1}
    # top-level의 알 수 없는 키도 보존.
    assert out["extraTopLevel"] == "preserve-me"


def test_normalize_handles_malformed_word_entry():
    """list 안에 dict 아닌 항목이 있어도 손실 없이 보존."""
    speech_result = {"wordResults": [_legacy_word_result(), "not-a-dict"]}
    out = _normalize_speech_result(speech_result)
    assert out["wordResults"][0]["original"] == "어머니"
    assert out["wordResults"][1] == "not-a-dict"


def test_normalize_returns_original_when_word_results_not_list():
    """wordResults 자체가 list가 아니면 원본 그대로 반환(데이터 손실 회피)."""
    speech_result = {"wordResults": "broken", "other": 1}
    out = _normalize_speech_result(speech_result)
    assert out == speech_result


def test_current_schema_version_is_two():
    """WS4가 도입하는 신규 버전 번호 자체를 픽스."""
    assert CURRENT_SCHEMA_VERSION == 2
