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


def test_classify_llm_parse_failure_accepts_fenced_json():
    """회귀(2026-05-21): ```json … ``` 펜스로 감싼 유효 응답을 분류기가 'empty'로
    오분류해, 파서가 멀쩡히 뽑은 items를 caller의 ``parse_status == "ok"`` 게이트가
    통째로 버리던 버그(sources.llm=0, 발음검색 피드백 빈약). 분류기는 파서와 동일한
    _strip_code_fence 를 써야 하므로 펜스가 있어도 'ok' 여야 한다.
    """
    fenced = '```json\n{"items": [{"wordIndex": 0, "content": "받침을 또렷이"}]}\n```'
    items = speech_service._parse_llm_json(fenced)
    assert items  # 파서는 정상 추출
    assert speech_service._classify_llm_parse_failure(fenced, items) == "ok"
    # 진짜 빈/비JSON/스키마 드리프트는 여전히 구분
    assert speech_service._classify_llm_parse_failure("", []) == "empty"
    assert speech_service._classify_llm_parse_failure("그냥 텍스트", []) == "non_json"
    assert speech_service._classify_llm_parse_failure('{"items": []}', []) == "malformed"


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
    # canonical/realized are normalized to 한글 자모 (never raw K-SAMPA) so the
    # FE never renders "vv"/"oo" to the learner. Input here is K-SAMPA to prove
    # the normalization holds even for legacy producers.
    assert feedback[0].canonical == "ㅓ"
    assert feedback[0].realized == "ㅗ"


def test_augment_uses_llm_when_response_is_fenced():
    """회귀(2026-05-21): gemini-2.5-flash가 JSON을 ```json 펜스로 감싸면 분류기
    버그로 LLM 피드백이 통째로 버려지고(sources.llm=0) rule/fallback만 남던 실측
    버그(발음검색 빈약 원인). 펜스 응답도 LLM이 반영돼 source='llm' 이어야 한다.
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
    fenced_llm = (
        "```json\n"
        + json.dumps(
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
            },
            ensure_ascii=False,
        )
        + "\n```"
    )
    with patch.object(speech_service, "generate_text", new=_mock_generate_text(fenced_llm)):
        out = _run(speech_service.augment_word_results([word]))
    feedback = out[0].feedback
    assert len(feedback) == 1
    assert feedback[0].source == "llm"  # 폴백이 아니라 LLM이 반영됨
    assert "둥글리지" in feedback[0].content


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


def test_augment_no_fallback_for_correct_word():
    """정발음(isCorrect=True)이고 룰·LLM 모두 비면 fallback을 붙이지 않는다.
    정발음 단어에 '조금 더 또렷이…'가 강제 부착되던 버그의 회귀 방지."""
    word = _make_word(
        is_correct=True, user="어머니", rule_feedback=[], phoneme_results=[]
    )
    with patch.object(
        speech_service, "generate_text", new=_mock_generate_text('{"items": []}')
    ):
        out = _run(speech_service.augment_word_results([word]))
    assert out[0].isCorrect is True
    assert out[0].feedback == [], "정발음에는 fallback이 붙으면 안 됨"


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


# ---------- K-SAMPA leakage guards (사용자 피드백에 음소 코드 노출 방지) ----------


def test_sanitize_ksampa_replaces_standalone_tokens():
    san = speech_service._sanitize_ksampa
    # 한글에 바로 붙은 코드도 격리·치환
    assert san("받침 ll을 약하게 발음했어요") == "받침 ㄹ을 약하게 발음했어요"
    assert san("c0 소리가 부정확해요") == "ㅈ 소리가 부정확해요"
    assert san("[k0]을 더 세게") == "[ㄱ]을 더 세게"
    assert san("ss와 s0를 구분하세요") == "ㅆ와 ㅅ를 구분하세요"
    # 이미 한글이거나 K-SAMPA가 없으면 변형 없음
    assert san("받침 ㄹ을 발음하세요") == "받침 ㄹ을 발음하세요"
    assert san("표준 발음을 들어보세요") == "표준 발음을 들어보세요"


def test_sanitize_ksampa_replaces_concatenated_runs():
    """LLM이 음소를 띄우지 않고 발음열을 통째로 뱉어도(연쇄 K-SAMPA) 한글로 치환된다.

    단독 토큰 정규식은 내부 토큰이 양옆 ASCII에 막혀 런을 통째로 놓쳤다.
    """
    san = speech_service._sanitize_ksampa
    assert san("표준발음은 aannyvng이에요") == "표준발음은 ㅏㄴㅕㅇ이에요"
    assert san("k0t0 소리") == "ㄱㄷ 소리"
    assert san("받침 nnxxll 처럼") == "받침 ㄴㅡㄹ 처럼"
    # 순수 K-SAMPA 런이 아니면(중간에 비토큰) 건드리지 않는다
    assert san("ngga 는 그대로") == "ngga 는 그대로"


def test_build_llm_payload_normalizes_ksampa_diagnosis():
    """진단 canonical/realized가 K-SAMPA로 들어와도 LLM payload엔 한글만 실린다."""
    ctx = speech_service.WordFeedbackContext(
        original="어머니",
        standardPronunciation="어머니",
        userPronunciation="오모니",
        isCorrect=False,
        ruleFeedback=[],
        diagnosis=[PhonemeResult(canonical="vv", realized="oo", syllableIndex=0)],
    )
    payload = speech_service._build_llm_payload([ctx])
    assert '"vv"' not in payload and '"oo"' not in payload
    assert "ㅓ" in payload and "ㅗ" in payload


def test_augment_sanitizes_ksampa_leaked_by_llm():
    """LLM이 지시를 어기고 K-SAMPA를 content에 노출해도 사용자에겐 한글만 간다."""
    diag = PhonemeResult(canonical="ㄹ", realized=None, syllableIndex=0)
    word = _make_word(rule_feedback=[], phoneme_results=[diag])
    llm = json.dumps(
        {
            "items": [
                {
                    "wordIndex": 0,
                    "content": "받침 ll을 더 또렷이 발음해 보세요.",
                    "severity": "warn",
                }
            ]
        }
    )
    with patch.object(speech_service, "generate_text", new=_mock_generate_text(llm)):
        out = _run(speech_service.augment_word_results([word]))
    contents = " ".join(f.content for f in out[0].feedback)
    assert "ll" not in contents
    assert "받침 ㄹ을" in contents


def test_augment_sanitizes_concatenated_ksampa_leaked_by_llm():
    """실전회화 회귀: LLM이 발음열을 통째(연쇄 K-SAMPA)로 노출해도 사용자에겐 한글만 간다.

    LLM 보강을 거치는 실전회화 피드백 메시지에서 'aannyvng' 같은 음소열이
    그대로 새던 실측 버그(2026-05-21)를 고정한다.
    """
    diag = PhonemeResult(canonical="ㅇ", realized=None, syllableIndex=0)
    word = _make_word(rule_feedback=[], phoneme_results=[diag])
    llm = json.dumps(
        {
            "items": [
                {
                    "wordIndex": 0,
                    "content": "표준 발음은 aannyvng 처럼 받침을 살려야 해요.",
                    "severity": "warn",
                }
            ]
        }
    )
    with patch.object(speech_service, "generate_text", new=_mock_generate_text(llm)):
        out = _run(speech_service.augment_word_results([word]))
    contents = " ".join(f.content for f in out[0].feedback)
    assert "aannyvng" not in contents
    assert "ㅏㄴㅕㅇ" in contents


def test_prompt_does_not_teach_ksampa():
    """프롬프트가 canonical을 K-SAMPA라 가르치던 회귀 — 한글 전제 + 가드 유지."""
    instr = speech_service._PRONUNCIATION_FEEDBACK_INSTRUCTION
    assert "K-SAMPA → 한글 대응" not in instr  # 거짓 매핑표 제거됨
    assert "영문 음소 코드" in instr  # K-SAMPA 출력 금지 가드 존재


# ---------- 표시 테이블 ↔ g2p 단일 진실 공급원 동기화 가드 ----------
#
# ``_KSAMPA_TO_JAMO_DISPLAY`` (이를 쓰는 _to_jamo_token / _sanitize_ksampa)는
# g2p 단일 진실 공급원 ``bareun_g2p...k_sampa_inverse._KSAMPA_TO_JAMO`` 의 손
# 복제본이다. g2p 에 음소가 추가됐는데 이 사본이 갱신되지 않으면 _to_jamo_token
# 이 미지 토큰을 K-SAMPA 코드 그대로 돌려주고(.get(tok, tok)), _sanitize_ksampa
# 의 정규식도 그 토큰을 못 잡아 사용자에게 영문 음소 코드가 노출된다. 키셋이
# g2p 인벤토리(onset/nucleus/coda)를 빠짐없이 커버하는지 강제한다.
#
# ai-service 는 Python 3.12 별도 환경이라 3.11 핀의 AI uv 워크스페이스가
# 설치돼 있지 않다. 하지만 동일 저장소 체크아웃 안에 g2p 소스가 있으므로 src
# 경로를 sys.path 에 얹어 단일 진실 공급원을 직접 읽는다(설치 의존이 아닌 소스
# 직접 참조). import 실패 시 가드가 무력화되므로 skip 하지 않고 그대로 실패시킨다.

# 호환 자모(Hangul Compatibility Jamo) 블록 경계 — 이 범위 안이면 한글 자모,
# k0/nn 같은 K-SAMPA ASCII 코드가 아니다.
_COMPAT_JAMO_LO = 0x3130
_COMPAT_JAMO_HI = 0x318F


def _g2p_ksampa_inventory() -> set[str]:
    """g2p 단일 진실 공급원의 K-SAMPA 인벤토리 키셋."""
    import sys
    from pathlib import Path

    repo_root = Path(__file__).resolve().parents[3]
    for rel in ("AI/packages/g2p/src", "AI/packages/common/src"):
        path = str(repo_root / rel)
        if path not in sys.path:
            sys.path.insert(0, path)
    from bareun_g2p.k_sampa_inverse import _KSAMPA_TO_JAMO

    return set(_KSAMPA_TO_JAMO)


def test_ksampa_display_covers_g2p_inventory():
    """_KSAMPA_TO_JAMO_DISPLAY 키셋이 g2p _KSAMPA_TO_JAMO 키셋과 정확히 일치한다."""
    source = _g2p_ksampa_inventory()
    display = set(speech_service._KSAMPA_TO_JAMO_DISPLAY)

    assert source, "g2p _KSAMPA_TO_JAMO 가 비어 있습니다 — 소스 import 실패?"

    missing = sorted(source - display)
    extra = sorted(display - source)

    assert not missing, (
        f"_KSAMPA_TO_JAMO_DISPLAY 가 g2p 인벤토리 음소를 누락했습니다: {missing}. "
        "bareun_g2p 에 음소가 추가됐는데 speech_service 의 표시 테이블이 갱신되지 "
        "않았습니다 — _to_jamo_token / _sanitize_ksampa 가 해당 토큰을 K-SAMPA "
        "코드 그대로 노출합니다. k_sampa_inverse.py 변경에 맞춰 갱신하세요."
    )
    assert not extra, (
        f"_KSAMPA_TO_JAMO_DISPLAY 에 g2p 인벤토리에 없는 음소가 있습니다: {extra}. "
        "g2p 에서 제거됐거나 오타입니다."
    )


def test_to_jamo_token_never_leaks_ksampa_code():
    """모든 g2p 토큰에 대해 _to_jamo_token 이 한글 자모를 돌려준다(코드 노출 X)."""
    for token in sorted(_g2p_ksampa_inventory()):
        out = speech_service._to_jamo_token(token)
        assert out and out != token, (
            f"_to_jamo_token({token!r}) 가 입력 K-SAMPA 코드를 그대로 반환 — "
            "표시 테이블 누락으로 사용자에게 음소 코드가 노출됩니다."
        )
        assert all(_COMPAT_JAMO_LO <= ord(ch) <= _COMPAT_JAMO_HI for ch in out), (
            f"_to_jamo_token({token!r}) = {out!r} 이 한글 자모가 아닙니다."
        )
