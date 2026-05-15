"""WS3 — LLM augmentation unit tests.

These tests exercise the hybrid rule + LLM path in
``app.services.speech_service.augment_word_results`` against a mocked
GenAI client. Failure modes (quota / malformed JSON / empty response /
unrelated text) must never produce ``feedback: []`` for any word.

asyncio entry points are driven via ``asyncio.run`` directly so the
package doesn't pick up a new pytest-asyncio dependency.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any
from unittest.mock import patch

from app.models.speech import (
    PhonemeResult,
    WordFeedback,
    WordPronunciationResult,
)
from app.services import speech_service


def _run(coro):
    return asyncio.run(coro)


def _make_word(
    *,
    original: str = "어머니",
    standard: str = "어머니",
    user: str = "오모니",
    is_correct: bool = False,
    rule_feedback: list[WordFeedback] | None = None,
    phoneme_results: list[PhonemeResult] | None = None,
) -> WordPronunciationResult:
    return WordPronunciationResult(
        original=original,
        standardPronunciation=standard,
        userPronunciation=user,
        isCorrect=is_correct,
        feedback=rule_feedback or [],
        phonemeResults=phoneme_results,
    )


# ---------- helpers ----------


def test_parse_llm_json_strips_code_fence():
    raw = '```json\n{"items": [{"wordIndex": 0, "content": "안녕"}]}\n```'
    items = speech_service._parse_llm_json(raw)
    assert items == [{"wordIndex": 0, "content": "안녕"}]


def test_parse_llm_json_handles_bare_array():
    raw = '[{"wordIndex": 1, "content": "tone"}]'
    items = speech_service._parse_llm_json(raw)
    assert items == [{"wordIndex": 1, "content": "tone"}]


def test_parse_llm_json_returns_empty_on_garbage():
    assert speech_service._parse_llm_json("hello world") == []
    assert speech_service._parse_llm_json("") == []
    assert speech_service._parse_llm_json("{not json") == []


# ---------- augment_word_results ----------


def _mock_generate_text(response: str | Exception):
    """Return an async function that mimics ``generate_text``.

    Pass an Exception class/instance to simulate a failure; pass a str
    to simulate the LLM body.
    """

    async def _fn(*args: Any, **kwargs: Any) -> str:
        if isinstance(response, Exception):
            raise response
        return response

    return _fn


def test_augment_words_passes_through_rule_feedback_when_correct():
    """Words with isCorrect=True and no diagnosis: LLM is skipped, no
    feedback is added. The result is byte-identical to the input."""
    rule = WordFeedback(type="발음 차이", content="잘하셨어요", severity="info")
    word = _make_word(is_correct=True, user="어머니", rule_feedback=[rule])
    with patch.object(
        speech_service, "generate_text", side_effect=AssertionError("must not be called")
    ):
        out = _run(speech_service.augment_word_results([word]))
    assert len(out) == 1
    assert out[0].isCorrect is True
    # Rule feedback passes through unchanged.
    assert [f.content for f in out[0].feedback] == ["잘하셨어요"]


def test_augment_words_adds_llm_message_when_rule_silent():
    """Word has a diagnosis but rule layer was silent → LLM fills it in
    and we keep the classification context attached.
    """
    diag = PhonemeResult(
        canonical="vv",
        realized="oo",
        isCorrect=False,
        syllableIndex=0,
        errorForm="SUBSTITUTION",
        l1Signature="ZH_VOWEL_EO_O_MERGER",
    )
    word = _make_word(rule_feedback=[], phoneme_results=[diag])
    llm = json.dumps(
        {
            "items": [
                {
                    "wordIndex": 0,
                    "syllableIndex": 0,
                    "type": "ㅓ/ㅗ 혼동",
                    "content": "어머니의 ㅓ를 ㅗ로 발음하셨어요. 입술을 둥글리지 마세요.",
                    "severity": "warn",
                }
            ]
        }
    )
    with patch.object(speech_service, "generate_text", new=_mock_generate_text(llm)):
        out = _run(speech_service.augment_word_results([word]))
    assert len(out) == 1
    feedback = out[0].feedback
    assert len(feedback) == 1
    assert feedback[0].source == "llm"
    # Classification carried forward from the matching diagnosis.
    assert feedback[0].l1Signature == "ZH_VOWEL_EO_O_MERGER"
    assert feedback[0].canonical == "vv"
    assert feedback[0].realized == "oo"


def test_augment_keeps_rule_feedback_and_appends_llm():
    """Rule already produced a message → LLM may augment with another
    entry, but the rule output is preserved verbatim."""
    rule = WordFeedback(
        type="ZH_VOWEL_EO_O_MERGER",
        content="어머니의 [ㅓ]를 [ㅗ]로 발음하셨어요. 입술을 평평하게 펴 보세요.",
        severity="warn",
        l1Signature="ZH_VOWEL_EO_O_MERGER",
        canonical="vv",
        realized="oo",
        syllableIndex=0,
        source="rule",
    )
    diag = PhonemeResult(
        canonical="vv",
        realized="oo",
        syllableIndex=0,
        errorForm="SUBSTITUTION",
        l1Signature="ZH_VOWEL_EO_O_MERGER",
    )
    word = _make_word(rule_feedback=[rule], phoneme_results=[diag])
    llm = json.dumps(
        {
            "items": [
                {
                    "wordIndex": 0,
                    "syllableIndex": 1,
                    "type": "발음 차이",
                    "content": "두 번째 음절의 모음도 다시 확인해 보세요.",
                    "severity": "info",
                }
            ]
        }
    )
    with patch.object(speech_service, "generate_text", new=_mock_generate_text(llm)):
        out = _run(speech_service.augment_word_results([word]))
    contents = [f.content for f in out[0].feedback]
    assert any("입술을 평평하게" in c for c in contents)
    assert any("두 번째 음절" in c for c in contents)


def test_augment_falls_back_to_rule_when_llm_fails():
    """LLM raises (e.g. 429 quota); rule layer's output must still be
    present. No silent empty []."""

    class FakeQuota(Exception):
        pass

    rule = WordFeedback(type="발음 차이", content="이미 룰이 만든 피드백", severity="info")
    diag = PhonemeResult(
        canonical="vv",
        realized="oo",
        syllableIndex=0,
        errorForm="SUBSTITUTION",
    )
    word = _make_word(rule_feedback=[rule], phoneme_results=[diag])
    with patch.object(
        speech_service, "generate_text", new=_mock_generate_text(FakeQuota("429"))
    ):
        out = _run(speech_service.augment_word_results([word]))
    assert len(out[0].feedback) == 1
    assert out[0].feedback[0].content == "이미 룰이 만든 피드백"


def test_augment_emits_fallback_when_rule_and_llm_both_silent():
    """Neither rule nor LLM produced anything → fallback fires so the
    user always sees something actionable."""
    diag = PhonemeResult(
        canonical="vv",
        realized="oo",
        syllableIndex=0,
        errorForm="SUBSTITUTION",
    )
    word = _make_word(rule_feedback=[], phoneme_results=[diag])
    # LLM returns empty items.
    with patch.object(
        speech_service, "generate_text", new=_mock_generate_text('{"items": []}')
    ):
        out = _run(speech_service.augment_word_results([word]))
    feedback = out[0].feedback
    assert feedback, "fallback must not return empty feedback"
    assert feedback[0].source == "fallback"
    assert feedback[0].content


def test_augment_emits_fallback_when_llm_returns_malformed_json():
    word = _make_word(
        rule_feedback=[],
        phoneme_results=[
            PhonemeResult(canonical="vv", realized="oo", syllableIndex=0)
        ],
    )
    with patch.object(
        speech_service, "generate_text", new=_mock_generate_text("not json at all")
    ):
        out = _run(speech_service.augment_word_results([word]))
    feedback = out[0].feedback
    assert feedback
    # Fallback is rule-derived ("발음 차이") since rule was silent.
    assert feedback[0].source == "fallback"


def test_augment_skips_llm_for_all_correct_words():
    """All words isCorrect=True and no diagnosis → no LLM round-trip."""
    words = [
        _make_word(is_correct=True, user="어머니"),
        _make_word(is_correct=True, original="가다", standard="가다", user="가다"),
    ]
    with patch.object(
        speech_service,
        "generate_text",
        side_effect=AssertionError("LLM must not be invoked"),
    ):
        out = _run(speech_service.augment_word_results(words))
    assert len(out) == 2
    # Words with no rule feedback and no diagnosis: also stay empty
    # because we don't fabricate praise (no fallback for correct words).
    assert out[0].feedback == [] or all(
        f.source != "llm" for f in out[0].feedback
    )


def test_augment_dedupes_repeated_messages():
    """When LLM restates the rule message verbatim, dedupe keeps one."""
    rule = WordFeedback(
        type="발음 차이",
        content="어머니의 [ㅓ]를 [ㅗ]로 발음하셨어요. 입술을 평평하게 펴 보세요.",
        severity="warn",
        syllableIndex=0,
        l1Signature="ZH_VOWEL_EO_O_MERGER",
        source="rule",
    )
    diag = PhonemeResult(canonical="vv", realized="oo", syllableIndex=0)
    word = _make_word(rule_feedback=[rule], phoneme_results=[diag])
    llm = json.dumps(
        {
            "items": [
                {
                    "wordIndex": 0,
                    "syllableIndex": 0,
                    "type": "발음 차이",
                    "content": rule.content,  # identical to rule
                    "severity": "warn",
                }
            ]
        }
    )
    with patch.object(speech_service, "generate_text", new=_mock_generate_text(llm)):
        out = _run(speech_service.augment_word_results([word]))
    # Dedupe keeps a single entry.
    assert len(out[0].feedback) == 1


def test_augment_accepts_dict_inputs():
    """Kafka consumer often passes wordResults as raw dicts. Should be
    coerced without re-validation by the caller."""
    word_dict = {
        "original": "어머니",
        "standardPronunciation": "어머니",
        "userPronunciation": "오모니",
        "isCorrect": False,
        "feedback": [],
        "phonemeResults": [
            {
                "canonical": "vv",
                "realized": "oo",
                "syllableIndex": 0,
                "errorForm": "SUBSTITUTION",
                "l1Signature": "ZH_VOWEL_EO_O_MERGER",
            }
        ],
    }
    llm = json.dumps(
        {
            "items": [
                {
                    "wordIndex": 0,
                    "syllableIndex": 0,
                    "content": "ㅓ를 ㅗ처럼 발음하셨어요.",
                    "severity": "warn",
                }
            ]
        }
    )
    with patch.object(speech_service, "generate_text", new=_mock_generate_text(llm)):
        out = _run(speech_service.augment_word_results([word_dict]))
    assert len(out) == 1
    assert out[0].original == "어머니"
    assert any(f.source == "llm" for f in out[0].feedback)


def test_augment_handles_text_only_response_without_fence():
    """Some LLM responses come without code fences — should still parse."""
    diag = PhonemeResult(canonical="vv", realized="oo", syllableIndex=0)
    word = _make_word(rule_feedback=[], phoneme_results=[diag])
    raw = '{"items":[{"wordIndex":0,"content":"ㅓ를 다시 발음해 보세요.","severity":"info"}]}'
    with patch.object(speech_service, "generate_text", new=_mock_generate_text(raw)):
        out = _run(speech_service.augment_word_results([word]))
    assert any("ㅓ를 다시" in f.content for f in out[0].feedback)
