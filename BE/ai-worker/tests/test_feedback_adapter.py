"""FeedbackResult → wordResults projection.

These tests exercise the adapter without the ASR model — fixtures are
built by running G2P + diagnose_utterance + build_feedback directly,
matching the recorded shape that pipeline.py would hand to the adapter.
"""

from __future__ import annotations

import pytest

from bareun_common.schemas import PhonemeTimestamp, RuleTrace
from bareun_common.taxonomy import L1, L1Signature, PhonologicalProcess
from bareun_feedback import attach_l1_signatures, build_feedback
from bareun_g2p import hangul_to_ksampa, to_g2p_result
from bareun_scoring import diagnose_utterance

from app.adapters.feedback_adapter import to_word_results


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


def _diagnose_with_realized(text: str, realized: list[str]):
    """Build (g2p, diagnosed) for a hand-crafted realized phoneme list."""
    g2p_out = to_g2p_result(text)
    canonical = hangul_to_ksampa(g2p_out.pronunciation)
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p_out.pronunciation,
        rule_traces=g2p_out.rule_traces,
    )
    return g2p_out, diag


def test_single_word_correct_pronunciation():
    g2p, diag = _diagnose_with_realized("달", ["t0", "aa", "ll"])
    fb = build_feedback(errors=diag.errors, input_text="달")
    results = to_word_results(
        input_text="달", g2p=g2p, diagnosed=diag.errors, feedback=fb
    )
    assert len(results) == 1
    assert results[0].original == "달"
    assert results[0].isCorrect is True
    assert results[0].feedback == []


def test_single_word_vi_coda_liquid_loss():
    """VI 학습자가 '달' 종성 ㄹ을 탈락 → VI_CODA_LIQUID_LOSS surfaced."""
    g2p, diag = _diagnose_with_realized("달", ["t0", "aa"])
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달", surface_policy="l1_only")
    results = to_word_results(
        input_text="달", g2p=g2p, diagnosed=enriched, feedback=fb
    )
    assert len(results) == 1
    word = results[0]
    assert word.original == "달"
    assert word.isCorrect is False
    assert len(word.feedback) == 1
    assert word.feedback[0].type == "종성 ㄹ"
    assert "ㄹ" in word.feedback[0].content


def test_two_words_only_second_has_error():
    """첫 단어는 정상, 두 번째 단어에 오류 — 버킷팅이 정확한지."""
    # "달 물" → 첫 단어 정상, 두 번째 단어에서 ㄹ 탈락.
    text = "달 물"
    canonical = hangul_to_ksampa(to_g2p_result(text).pronunciation)
    # 첫 단어 ㄹ 살아있고 두 번째 단어 ㄹ만 탈락
    realized = ["t0", "aa", "ll", "mm", "uu"]  # 달 + 무 (물의 ㄹ 탈락)
    g2p = to_g2p_result(text)
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text=text)
    results = to_word_results(
        input_text=text, g2p=g2p, diagnosed=enriched, feedback=fb
    )
    assert [r.original for r in results] == ["달", "물"]
    assert results[0].isCorrect is True
    assert results[0].feedback == []
    assert results[1].isCorrect is False
    assert len(results[1].feedback) == 1
    assert results[1].feedback[0].type == "종성 ㄹ"


def test_process_message_surfaces_under_l1_plus_process():
    """비음화 미적용 → l1_plus_process 정책에서 process 라벨 사용."""
    text = "국물"
    canonical = ["k0", "uu", "ng", "mm", "uu", "ll"]
    realized = ["k0", "uu", "k0", "mm", "uu", "ll"]
    rule_traces = [
        RuleTrace(
            rule_id=PhonologicalProcess.NASALIZATION.value,
            name="비음화",
            before="국물",
            after="궁물",
            char_span=(0, 1),
        )
    ]
    g2p = to_g2p_result(text)
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation="궁물",
        rule_traces=rule_traces,
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)  # no VI sig fires
    fb = build_feedback(
        errors=enriched, input_text=text, surface_policy="l1_plus_process"
    )
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=enriched,
        feedback=fb,
        surface_policy="l1_plus_process",
    )
    assert len(results) == 1
    word = results[0]
    assert word.isCorrect is False
    assert word.feedback[0].type == "비음화"


def test_l1_only_hides_process_diagnoses():
    """기본 정책에서는 process-only 오류가 wordResults에도 안 나타나야."""
    text = "국물"
    canonical = ["k0", "uu", "ng", "mm", "uu", "ll"]
    realized = ["k0", "uu", "k0", "mm", "uu", "ll"]
    rule_traces = [
        RuleTrace(
            rule_id=PhonologicalProcess.NASALIZATION.value,
            name="비음화",
            before="국물",
            after="궁물",
            char_span=(0, 1),
        )
    ]
    g2p = to_g2p_result(text)
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation="궁물",
        rule_traces=rule_traces,
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text=text)  # l1_only default
    results = to_word_results(
        input_text=text, g2p=g2p, diagnosed=enriched, feedback=fb
    )
    assert len(results) == 1
    assert results[0].isCorrect is True
    assert results[0].feedback == []


def test_skipped_reason_marks_all_words_unclear():
    """utterance guard 발사 → 모든 word `(불명확)`, 첫 word에만 안내 메시지."""
    g2p = to_g2p_result("안녕하세요")
    # Empty diagnosed list with a skip — represents the alignment guard.
    results = to_word_results(
        input_text="안녕하세요",
        g2p=g2p,
        diagnosed=[],
        feedback=build_feedback(errors=[], input_text="안녕하세요"),
        skipped_reason="length_deviation",
    )
    assert len(results) == 1
    assert results[0].isCorrect is False
    assert results[0].userPronunciation == "(불명확)"
    assert results[0].feedback[0].type == "읽기 오류"


def test_empty_input_text_returns_empty():
    g2p = to_g2p_result("")
    results = to_word_results(
        input_text="",
        g2p=g2p,
        diagnosed=[],
        feedback=build_feedback(errors=[], input_text=""),
    )
    assert results == []


@pytest.mark.parametrize(
    "text",
    ["안녕하세요", "달 물 별", "한국 사람"],
    ids=["single", "three_words", "two_words"],
)
def test_correct_pronunciation_all_words_pass(text):
    """정답 발음으로 호출 시 모든 word isCorrect=True."""
    canonical = hangul_to_ksampa(to_g2p_result(text).pronunciation)
    g2p = to_g2p_result(text)
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=canonical,  # identical = no errors
        realized_timestamps=_ts(canonical),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    fb = build_feedback(errors=diag.errors, input_text=text)
    results = to_word_results(
        input_text=text, g2p=g2p, diagnosed=diag.errors, feedback=fb
    )
    assert len(results) == len(text.split())
    assert all(r.isCorrect for r in results)
    assert all(r.feedback == [] for r in results)
