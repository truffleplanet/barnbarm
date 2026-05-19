"""WS1: ``to_scoring_result`` adapter — UtteranceDiagnosis → ScoringResult.

Covers the wire-shape projection that downstream consumers (ai-service
LLM prompt, BE Kafka payload) read. Important properties:

* ``gop_scores`` order matches alignment canonical order.
* Skipped utterances produce empty ScoringResult (caller branches on
  empty payload, not on missing field).
* Forced-align score takes precedence over ASR posterior for the GOP
  score field; both clamp to [0, 1].
"""

from __future__ import annotations

from bareun_common.schemas import ForcedAlignSpan, PhonemeTimestamp
from bareun_common.taxonomy import L1
from bareun_g2p import hangul_to_ksampa, to_g2p_result
from bareun_scoring import diagnose_utterance
from bareun_scoring.diagnosis import to_scoring_result


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


def test_correct_pronunciation_all_gop_correct():
    text = "달"
    canonical = hangul_to_ksampa(to_g2p_result(text).pronunciation)
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=canonical,
        realized_timestamps=_ts(canonical),
        canonical_pronunciation=to_g2p_result(text).pronunciation,
        rule_traces=[],
    )
    sr = to_scoring_result(diag)
    assert len(sr.gop_scores) == len(canonical)
    assert all(g.label == "correct" for g in sr.gop_scores)
    assert all(g.score == 1.0 for g in sr.gop_scores)
    assert sr.errors == []


def test_omission_marked_missing():
    """ㄹ 종성 탈락 → 해당 canonical에 missing 라벨."""
    g2p = to_g2p_result("달")
    canonical = hangul_to_ksampa(g2p.pronunciation)
    realized = ["t0", "aa"]
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    sr = to_scoring_result(diag)
    # 3 canonical phonemes; last one is the missing ㄹ.
    assert len(sr.gop_scores) == 3
    labels = [g.label for g in sr.gop_scores]
    assert labels == ["correct", "correct", "missing"]
    # ㄹ는 score 0.0 (forced-align/posterior 없으니 fallback).
    assert sr.gop_scores[-1].score == 0.0
    # errors 스트림에는 deletion 1건.
    assert len(sr.errors) == 1
    assert sr.errors[0].type == "deletion"
    assert sr.errors[0].canonical == "ll"


def test_substitution_marked_mispronounced():
    """ㄱ → ㅁ 치환 → mispronounced 라벨."""
    canonical = ["k0", "uu", "k0", "pp", "aa", "p0"]
    realized = ["k0", "uu", "mm", "pp", "aa", "p0"]
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation="국밥",
        rule_traces=[],
        realized_posteriors=[0.9] * len(realized),  # gate 통과
    )
    sr = to_scoring_result(diag)
    labels = [g.label for g in sr.gop_scores]
    assert "mispronounced" in labels
    # 치환된 canonical 위치(인덱스 2)에 mispronounced + score=0.9 (posterior).
    assert sr.gop_scores[2].label == "mispronounced"
    assert sr.gop_scores[2].score == 0.9


def test_skipped_returns_empty_scoring_result():
    """skipped_reason 발생 시 빈 ScoringResult — 캘러는 이걸로 분기.

    H2 hotfix (2026-05-19): high_error_rate path 는 이제 wholesale-drop
    하지 않고 top-N truncation 으로 변경됨. 본 테스트는 ``too short``
    guard (canonical < 3) 케이스만 검증한다 — 이쪽 guard 는 hotfix 와
    무관하게 빈 결과를 반환해야 한다.
    """
    canonical = ["t0", "aa"]  # canonical_len < 3 → 무조건 skip
    realized = ["t0", "aa"]
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation="다",
        rule_traces=[],
    )
    assert diag.skipped_reason is not None
    sr = to_scoring_result(diag)
    assert sr.gop_scores == []
    assert sr.errors == []
    assert sr.timestamps == []


def test_forced_align_score_normalized_to_unit():
    """forced_align_score(log-prob)가 [0,1] 정규화되어 GopScore.score로."""
    canonical = ["t0", "aa", "ll"]
    realized = ["t0", "aa", "ll"]
    # forced_align_spans 제공: ㄹ만 매우 낮은 score.
    spans = [
        ForcedAlignSpan(phoneme="t0", start_frame=0, end_frame=5, score=-0.1),
        ForcedAlignSpan(phoneme="aa", start_frame=5, end_frame=10, score=-0.2),
        ForcedAlignSpan(phoneme="ll", start_frame=10, end_frame=15, score=-3.0),
    ]
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation="달",
        rule_traces=[],
        forced_align_spans=spans,
        distortion_score=-1.5,  # ㄹ만 트리거
    )
    # ㄹ는 DISTORTION으로 진단됨.
    assert any(e.tags.error_form is not None for e in diag.errors)
    sr = to_scoring_result(diag)
    # gop_scores는 canonical 3개.
    assert len(sr.gop_scores) == 3
    # ㄹ의 score는 exp(-3.0) ≈ 0.050 (정규화).
    ll_score = sr.gop_scores[2].score
    assert 0.04 < ll_score < 0.06


def test_clamp_score_to_unit():
    """exp 정규화가 [0,1]을 벗어나지 않도록 clamp."""
    canonical = ["t0", "aa", "ll"]
    realized = ["t0", "aa", "ll"]
    # 극단적 log-prob.
    spans = [
        ForcedAlignSpan(phoneme="t0", start_frame=0, end_frame=5, score=-1000.0),
        ForcedAlignSpan(phoneme="aa", start_frame=5, end_frame=10, score=-0.2),
        ForcedAlignSpan(phoneme="ll", start_frame=10, end_frame=15, score=-0.2),
    ]
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation="달",
        rule_traces=[],
        forced_align_spans=spans,
    )
    sr = to_scoring_result(diag)
    # 모든 score가 [0,1] 범위 내.
    for g in sr.gop_scores:
        assert 0.0 <= g.score <= 1.0
