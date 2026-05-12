"""Reading-performance gate tests.

Synthesizes WordEmission streams that mimic faster-whisper word-level
output for each Part 0 category.
"""

from __future__ import annotations

from bareun_common.taxonomy import ReadingPerformanceError
from bareun_scoring.reading_performance import (
    WordEmission,
    detect_reading_performance,
)


def _w(word: str, start: float, end: float, lp: float = -0.3) -> WordEmission:
    return WordEmission(word=word, start=start, end=end, avg_logprob=lp)


def test_valid_attempt_returns_none():
    canonical = "안녕하세요"
    words = [_w("안녕하세요", 0.0, 1.0)]
    res = detect_reading_performance(
        canonical_text=canonical, word_emissions=words
    )
    assert res.kind is None


def test_filler_at_start_detected():
    canonical = "안녕하세요"
    words = [_w("어", 0.0, 0.3), _w("안녕하세요", 0.5, 1.5)]
    res = detect_reading_performance(
        canonical_text=canonical, word_emissions=words
    )
    assert res.kind == ReadingPerformanceError.FILLER
    assert "어" in res.detail


def test_lexical_insertion_detected():
    """Realized is ~1.6x longer than canonical → INSERTION_LEXICAL."""
    canonical = "학교에 가요"
    words = [
        _w("학교에", 0.0, 0.5),
        _w("지금 조금 늦게", 0.6, 1.5),
        _w("가요", 1.6, 2.0),
    ]
    res = detect_reading_performance(
        canonical_text=canonical, word_emissions=words
    )
    assert res.kind == ReadingPerformanceError.INSERTION_LEXICAL


def test_lexical_omission_detected():
    """Realized is ~0.5x of canonical length → OMISSION_LEXICAL."""
    canonical = "맛있는 빨간 사과를 천천히 먹어요"
    words = [_w("사과를", 0.0, 0.5), _w("먹어요", 0.6, 1.0)]
    res = detect_reading_performance(
        canonical_text=canonical, word_emissions=words
    )
    assert res.kind == ReadingPerformanceError.OMISSION_LEXICAL


def test_lexical_substitution_detected():
    canonical = "사과를 먹어요"
    words = [_w("오렌지를", 0.0, 0.5), _w("먹어요", 0.6, 1.0)]
    res = detect_reading_performance(
        canonical_text=canonical, word_emissions=words
    )
    assert res.kind == ReadingPerformanceError.SUBSTITUTION_LEXICAL


def test_restart_detected():
    canonical = "안녕하세요"
    words = [_w("안녕하세요", 0.0, 0.5), _w("안녕하세요", 0.7, 1.5)]
    res = detect_reading_performance(
        canonical_text=canonical, word_emissions=words
    )
    assert res.kind == ReadingPerformanceError.RESTART


def test_mumbling_via_low_logprob():
    canonical = "안녕하세요"
    words = [_w("안녕", 0.0, 0.3, lp=-1.5), _w("세요", 0.4, 0.8, lp=-1.2)]
    res = detect_reading_performance(
        canonical_text=canonical, word_emissions=words
    )
    assert res.kind == ReadingPerformanceError.MUMBLING


def test_mumbling_via_no_emissions_with_audio():
    canonical = "안녕하세요"
    res = detect_reading_performance(
        canonical_text=canonical, word_emissions=[], audio_duration=2.0
    )
    assert res.kind == ReadingPerformanceError.MUMBLING


def test_no_emissions_no_audio_returns_valid():
    """Empty submission with no audio is not mumbling — likely just nothing recorded."""
    res = detect_reading_performance(
        canonical_text="안녕하세요", word_emissions=[], audio_duration=None
    )
    assert res.kind is None


def test_high_edit_rate_classified_as_substitution():
    """4-word canonical, 1 matches, 3 different → 75% edit rate → SUB lexical."""
    canonical = "오늘은 날씨가 정말 좋아요"
    words = [
        _w("내일은", 0.0, 0.4),
        _w("바람이", 0.5, 0.9),
        _w("정말", 1.0, 1.3),
        _w("불어요", 1.4, 1.8),
    ]
    res = detect_reading_performance(
        canonical_text=canonical, word_emissions=words
    )
    assert res.kind == ReadingPerformanceError.SUBSTITUTION_LEXICAL


def test_filler_priority_over_lexical_when_only_filler_diff():
    """One filler, no other lexical diff → FILLER, not INSERTION_LEXICAL."""
    canonical = "안녕하세요"
    words = [_w("어", 0.0, 0.2), _w("안녕하세요", 0.3, 1.3)]
    res = detect_reading_performance(
        canonical_text=canonical, word_emissions=words
    )
    assert res.kind == ReadingPerformanceError.FILLER


def test_canonical_filler_not_flagged():
    """If '어' appears in canonical (rare but possible in dialogue), don't tag."""
    canonical = "어 그래요"
    words = [_w("어", 0.0, 0.2), _w("그래요", 0.3, 0.9)]
    res = detect_reading_performance(
        canonical_text=canonical, word_emissions=words
    )
    assert res.kind is None
