"""FeedbackResult → wordResults projection.

These tests exercise the adapter without the ASR model — fixtures are
built by running G2P + diagnose_utterance + build_feedback directly,
matching the recorded shape that pipeline.py would hand to the adapter.

WS1 contract additions:
* "(불명확)" sentinel is gone — see ``test_skipped_reason_no_unclear_label``.
* userPronunciation is sliced from ``recognized_text`` — see
  ``test_recognized_text_slicing`` / ``test_recognized_text_mismatch_*``.
* phonemeResults is attached to wordResult when errors exist.
"""

from __future__ import annotations

import pytest

from bareun_common.schemas import DrillPair, FeedbackResult, HighlightSpan, PhonemeTimestamp, RuleTrace
from bareun_common.taxonomy import L1, L1Signature, PhonologicalProcess
from bareun_feedback import attach_l1_signatures, build_feedback
from bareun_g2p import hangul_to_ksampa, ksampa_to_hangul, to_g2p_result
from bareun_scoring import diagnose_utterance

from app.adapters.feedback_adapter import to_drill_pairs, to_word_results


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


@pytest.fixture(
    params=[
        # 학습자가 "휴가"를 빼고 또박또박 발음 (어절 경계 살아있는 재구성).
        "때 어디에 여행 가고 시퍼요",
        # 동일하지만 ASR 가 공백 없이 한 덩어리로 재구성한 경우.
        "때어디에여행가고시퍼요",
    ],
    ids=["spaced", "no_space"],
)
def track_bb_first_word(request):
    """ISSUE 1 케이스: "휴가 때 어디에 여행 가고 싶어요"에서 첫 단어 "휴가"를 뺀
    발화. (input_text, realized_phonemes) 반환."""
    text = "휴가 때 어디에 여행 가고 싶어요"
    realized = hangul_to_ksampa(request.param)
    return text, realized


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
    """l1_only 정책에서는 process-only 오류가 wordResults에도 안 나타나야."""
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
    # explicit l1_only; default is now l1_plus_process.
    fb = build_feedback(errors=enriched, input_text=text, surface_policy="l1_only")
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=enriched,
        feedback=fb,
        surface_policy="l1_only",
    )
    assert len(results) == 1
    assert results[0].isCorrect is True
    assert results[0].feedback == []


# ---------------------------------------------------------------------------
# WS1: "(불명확)" 제거 + recognized_text slicing + notice 분리
# ---------------------------------------------------------------------------


def test_skipped_reason_no_unclear_label():
    """utterance guard 발사 → 모든 word `(불명확)` 라벨 사용 금지.

    Notice는 첫 word에 부착, recognized_text가 비어 있으면 모든 word의
    ``userPronunciation``은 빈 문자열. 어떤 문자열에도 "불명확"이 나오면 안 됨.
    """
    g2p = to_g2p_result("안녕하세요")
    results = to_word_results(
        input_text="안녕하세요",
        g2p=g2p,
        diagnosed=[],
        feedback=build_feedback(errors=[], input_text="안녕하세요"),
        skipped_reason="length_deviation",
    )
    assert len(results) == 1
    assert results[0].isCorrect is False
    # 가장 중요한 보장: "(불명확)" 문자열 절대 금지.
    assert results[0].userPronunciation == ""
    assert "불명확" not in results[0].userPronunciation
    # 사유는 notice 필드로 분리.
    assert results[0].notice is not None
    assert results[0].notice.type == "reading_performance"
    assert "또박" in results[0].notice.message  # READING_PERF_DEFAULT_CONTENT 사용
    # H2 hotfix 2026-05-19 — skipped utterances surface the notice text as
    # a generic WordFeedback so FE renders something in the feedback column
    # too (pre-hotfix the column was silently empty, producing the
    # observed "feedback 0건" UX bug).
    assert len(results[0].feedback) == 1
    assert results[0].feedback[0].content == results[0].notice.message
    assert results[0].feedback[0].type == "발음 재시도"


def test_skipped_reason_with_recognized_text_slices_per_word():
    """skipped_reason이라도 recognized_text가 있으면 word별 slice 사용."""
    g2p = to_g2p_result("어머니가 시장에 간다")
    results = to_word_results(
        input_text="어머니가 시장에 간다",
        g2p=g2p,
        diagnosed=[],
        feedback=build_feedback(errors=[], input_text="어머니가 시장에 간다"),
        skipped_reason="length_deviation",
        recognized_text="어무니가 시잔에 간다",
    )
    assert len(results) == 3
    assert results[0].userPronunciation == "어무니가"
    assert results[1].userPronunciation == "시잔에"
    assert results[2].userPronunciation == "간다"
    # notice는 첫 word에만.
    assert results[0].notice is not None
    assert results[1].notice is None
    assert results[2].notice is None
    # "(불명확)" 라벨 어디에도 없어야.
    for r in results:
        assert "불명확" not in r.userPronunciation


def test_recognized_text_slicing_normal_path():
    """일반 경로에서도 userPronunciation은 recognized_text의 word slice."""
    text = "달 물"
    canonical = hangul_to_ksampa(to_g2p_result(text).pronunciation)
    realized = ["t0", "aa", "ll", "mm", "uu", "ll"]
    g2p = to_g2p_result(text)
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    fb = build_feedback(errors=diag.errors, input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=diag.errors,
        feedback=fb,
        recognized_text="달 물",  # 사용자가 정확히 발음
    )
    assert results[0].userPronunciation == "달"
    assert results[1].userPronunciation == "물"


def test_recognized_text_empty_fallback_to_empty_string():
    """recognized_text가 비어 있으면 userPronunciation도 빈 문자열.

    절대 tok/std로 폴백하면 안 된다는 점이 WS1 핵심 보장.
    """
    g2p, diag = _diagnose_with_realized("달", ["t0", "aa"])  # ㄹ 탈락
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달", surface_policy="l1_only")
    results = to_word_results(
        input_text="달",
        g2p=g2p,
        diagnosed=enriched,
        feedback=fb,
        recognized_text="",  # WS2 아직 미머지
    )
    assert results[0].userPronunciation == ""
    # 옛 폴백("달" 자체)이었다면 == "달"일 텐데 그래선 안 됨.
    assert results[0].userPronunciation != "달"
    assert results[0].userPronunciation != g2p.pronunciation


def test_recognized_text_mismatch_no_alignment_distributes_proportionally():
    """alignment이 없고 토큰 수도 mismatch면 음절 비례로 분배 (전체 word 0 금지).

    구버그: 공백 없는 recognized_text는 전부 첫 word에 매칭됐다. 이제
    alignment이 없을 때(예: 진단 스킵)도 "전체 word 0" 대신 음절 수에 비례한
    연속 슬라이스로 분배한다. recognizer가 만든 음절은 하나도 버리지 않는다.
    """
    g2p = to_g2p_result("어머니가 간다")
    results = to_word_results(
        input_text="어머니가 간다",
        g2p=g2p,
        diagnosed=[],
        feedback=build_feedback(errors=[], input_text="어머니가 간다"),
        recognized_text="어무니가간다",  # 공백 없이 한 덩어리, alignment 미제공
    )
    # 5음절 / 2단어 → 3 + 2 (앞 단어가 나머지 흡수)
    assert results[0].userPronunciation == "어무니"
    assert results[1].userPronunciation == "가간다"
    # 구버그 회귀 가드: 전체가 word 0에 몰리면 안 됨.
    assert results[1].userPronunciation != ""
    # 음절 손실 없음: 재구성 합치면 원본과 동일.
    assert "".join(r.userPronunciation for r in results) == "어무니가간다"
    # 어디에도 "(불명확)" 없어야.
    for r in results:
        assert "불명확" not in r.userPronunciation


def test_recognized_text_word_split_via_phoneme_alignment():
    """버그 재현 케이스: 공백 없는 recognized_text를 음소 정렬로 단어별 분배.

    표준: "휴가 때 어디에 여행 가고 싶어요" / ASR: "휴가대거기애여행가고서요"
    (한 덩어리). split() 토큰은 1개라 6단어와 mismatch → 음소 정렬 투영으로
    각 단어가 자기 구간만 보여줘야 한다 (구버그: 전부 첫 단어 "휴가"에 매칭).
    """
    text = "휴가 때 어디에 여행 가고 싶어요"
    g2p = to_g2p_result(text)
    canonical = hangul_to_ksampa(g2p.pronunciation)
    realized = hangul_to_ksampa("휴가대거기애여행가고서요")
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    fb = build_feedback(errors=diag.errors, input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=diag.errors,
        feedback=fb,
        recognized_text="휴가대거기애여행가고서요",
        alignment=diag.alignment,
    )
    assert len(results) == 6
    user = [r.userPronunciation for r in results]
    # 핵심: 전부 첫 단어에 몰리지 않는다 (구버그 가드).
    assert user[0] != "휴가대거기애여행가고서요"
    # 정확히 정렬된 단어들은 제대로 복원된다.
    assert user[0] == "휴가"
    assert user[3] == "여행"
    assert user[4] == "가고"
    # 모든 단어가 비어있지 않고 각자 자기 구간을 가진다.
    assert all(u for u in user)
    # 재구성된 음절 총량이 recognizer 출력과 동일 (음절 손실/발명 없음).
    assert sum(len(u) for u in user) == len("휴가대거기애여행가고서요")
    for r in results:
        assert "불명확" not in r.userPronunciation


def test_word_split_alignment_with_dropped_syllable():
    """학습자가 두 번째 단어 음절을 통째로 빠뜨려도 단어 경계가 유지된다.

    "달 물 별"에서 가운데 "물"의 음소를 모두 탈락시키면 (delete ops),
    realized에는 "물" 음소가 없다. 정렬 투영은 그 단어를 빈 문자열로 남기고
    나머지 단어는 자기 음소만 보여준다.
    """
    text = "달 물 별"
    g2p = to_g2p_result(text)
    canonical = hangul_to_ksampa(g2p.pronunciation)
    # 달 (t0 aa ll) + (물 탈락) + 별 (p0 yv ll)
    realized = ["t0", "aa", "ll", "p0", "yv", "ll"]
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    fb = build_feedback(errors=diag.errors, input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=diag.errors,
        feedback=fb,
        recognized_text="달별",  # 가운데 단어 통째로 사라진 한 덩어리
        alignment=diag.alignment,
    )
    assert len(results) == 3
    user = [r.userPronunciation for r in results]
    assert user[0] == "달"
    assert user[1] == ""  # 탈락한 단어는 빈 문자열
    assert user[2] == "별"


def test_word_split_first_word_dropped_keeps_alignment(track_bb_first_word):
    """ISSUE 1: 첫 단어를 통째로 빼고 발음해도 정렬이 밀리지 않는다.

    "휴가 때 어디에 여행 가고 싶어요"에서 학습자가 "휴가"를 빼고 "때 어디에 여행
    가고 싶어요"를 발음. 버그(트랙 AA QA): "여행"이 "휴가" 위치에 매치되고 나머지
    단어 순서가 밀려 여행 피드백이 사라짐.

    fix: 누락된 첫 단어는 빈 문자열로 남고, 나머지 단어는 자기 음소 구간만 받는다.
    leading carry-forward 가 word 0 로 기본값을 두지 않고 다음 앵커를 보며,
    앵커 단어는 단조 증가로 클램프되어 뒤 단어의 음소가 앞으로 새지 않는다.
    """
    text, realized = track_bb_first_word
    g2p = to_g2p_result(text)
    canonical = hangul_to_ksampa(g2p.pronunciation)
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    fb = build_feedback(errors=diag.errors, input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=diag.errors,
        feedback=fb,
        recognized_text=ksampa_to_hangul(realized),
        alignment=diag.alignment,
    )
    assert len(results) == 6
    user = [r.userPronunciation for r in results]
    # 누락된 첫 단어는 비어 있어야 한다.
    assert user[0] == ""
    # "여행"(word 3)은 자기 자리에 남고, 절대 word 0("휴가")에 흡수되지 않는다.
    assert "여행" not in user[0]
    assert user[3] == "여행"
    # 뒤 단어들도 자기 구간을 정확히 유지.
    assert user[1] == "때"
    assert user[4] == "가고"
    # 음절 손실/발명 없음.
    assert sum(len(u) for u in user) == len(ksampa_to_hangul(realized))


def test_word_split_leading_fragment_does_not_shift_words():
    """첫 단어 앞에 군더더기(필러/노이즈) 음소가 붙어도 뒤 단어가 밀리지 않는다.

    "음 때 어디에 …"처럼 leading filler 음소가 word 0 에 붙더라도, 나머지 단어는
    자기 자리를 지켜야 한다 (carry-forward look-ahead + 단조 클램프).
    """
    text = "휴가 때 어디에 여행 가고 싶어요"
    g2p = to_g2p_result(text)
    canonical = hangul_to_ksampa(g2p.pronunciation)
    realized = hangul_to_ksampa("음 때 어디에 여행 가고 시퍼요")
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    fb = build_feedback(errors=diag.errors, input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=diag.errors,
        feedback=fb,
        recognized_text=ksampa_to_hangul(realized),
        alignment=diag.alignment,
    )
    user = [r.userPronunciation for r in results]
    # 핵심: 뒤 단어들이 제자리.
    assert user[3] == "여행"
    assert user[4] == "가고"


def test_word_split_alignment_with_inserted_phoneme():
    """삽입 음소(canonical 앵커 없음)는 직전 단어로 carry-forward 된다."""
    text = "달 별"
    g2p = to_g2p_result(text)
    canonical = hangul_to_ksampa(g2p.pronunciation)
    # 달 (t0 aa ll) + 삽입 모음 (xx) + 별 (p0 yv ll)
    realized = ["t0", "aa", "ll", "xx", "p0", "yv", "ll"]
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    fb = build_feedback(errors=diag.errors, input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=diag.errors,
        feedback=fb,
        recognized_text="다르별",
        alignment=diag.alignment,
    )
    assert len(results) == 2
    # 삽입 음소가 어디로 가든 단어가 둘 다 비지 않고, 음절 손실이 없어야 한다.
    user = [r.userPronunciation for r in results]
    assert all(u for u in user)
    assert user[1].endswith("별")


def test_word_split_empty_recognized_with_alignment_stays_empty():
    """recognized_text가 비어 있으면 alignment이 있어도 전부 빈 문자열.

    WS1 보장: recognizer가 아무 것도 못 냈으면 텍스트를 발명하지 않는다.
    """
    text = "달 물"
    g2p = to_g2p_result(text)
    canonical = hangul_to_ksampa(g2p.pronunciation)
    realized = ["t0", "aa", "ll", "mm", "uu", "ll"]
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    fb = build_feedback(errors=diag.errors, input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=diag.errors,
        feedback=fb,
        recognized_text="",  # recognizer 빈 출력
        alignment=diag.alignment,
    )
    assert all(r.userPronunciation == "" for r in results)


def test_word_split_whitespace_preserved_takes_precedence():
    """recognized_text에 공백이 살아 토큰 수가 맞으면 정렬 투영보다 우선한다."""
    text = "달 물"
    g2p = to_g2p_result(text)
    canonical = hangul_to_ksampa(g2p.pronunciation)
    realized = ["t0", "aa", "ll", "mm", "uu", "ll"]
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    fb = build_feedback(errors=diag.errors, input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=diag.errors,
        feedback=fb,
        recognized_text="다 무",  # 공백 살아있음(2토큰) → 그대로 사용
        alignment=diag.alignment,
    )
    assert [r.userPronunciation for r in results] == ["다", "무"]


def test_phoneme_results_attached_to_word_with_errors():
    """단어에 진단 오류가 있으면 phonemeResults에 채워져 wordResult에 부착."""
    g2p, diag = _diagnose_with_realized("달", ["t0", "aa"])  # ㄹ 탈락
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달", surface_policy="l1_only")
    results = to_word_results(
        input_text="달", g2p=g2p, diagnosed=enriched, feedback=fb
    )
    assert len(results) == 1
    word = results[0]
    assert word.phonemeResults is not None
    assert len(word.phonemeResults) == 1
    pr = word.phonemeResults[0]
    # OMISSION → realized=None, isCorrect=False.
    assert pr.isCorrect is False
    assert pr.realized is None
    # errorForm should match the diagnosed form.
    assert pr.errorForm == "OMISSION"
    # VI L1 sig should propagate.
    assert pr.l1Signature == L1Signature.VI_CODA_LIQUID_LOSS.value


def test_phoneme_results_none_when_no_errors():
    """정상 발음 word는 phonemeResults=None (FE 분기용)."""
    g2p, diag = _diagnose_with_realized("달", ["t0", "aa", "ll"])
    fb = build_feedback(errors=diag.errors, input_text="달")
    results = to_word_results(
        input_text="달", g2p=g2p, diagnosed=diag.errors, feedback=fb
    )
    assert results[0].phonemeResults is None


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
    # phonemeResults=None for all-correct.
    assert all(r.phonemeResults is None for r in results)


# ---------------------------------------------------------------------------
# ISSUE 2: isCorrect is decided at the PHONEME level, not by comparing the
# ksampa_to_hangul reconstruction against the canonical Hangul. The round-trip
# is lossy/ambiguous (nucleus ee/ye/we reconstruct to a different but valid
# syllable: 노타→노타 ok, but 계세요→걔새요, 세계→새걔, 뭐예요→뭐얘요), so a
# char-level Hangul comparison flagged perfect pronunciations as wrong.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    ["노타", "계세요", "세계 여행", "뭐예요", "어디에 가요", "할게요"],
    ids=["nota", "gyeseyo", "segye", "mwoyeyo", "eodie", "halgeyo"],
)
def test_issue2_perfect_phonemes_correct_despite_recon_ambiguity(text):
    """음소가 완벽히 일치하면 한글 역변환이 모호하게 달라져도 isCorrect=True.

    realized == canonical (정확 발음). recognized_text 는 ksampa_to_hangul 로
    재구성하므로 ee/ye/we 모음에서 표준과 다른 한글이 나올 수 있으나, isCorrect 는
    음소 정렬로 판정하므로 영향받지 않는다 (트랙 AA 보고서 §6 의 역변환 모호성).
    """
    g2p = to_g2p_result(text)
    canonical = hangul_to_ksampa(g2p.pronunciation)
    realized = list(canonical)  # 완벽 발음
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    assert len(diag.errors) == 0
    fb = build_feedback(errors=diag.errors, input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=diag.errors,
        feedback=fb,
        recognized_text=ksampa_to_hangul(realized),
        alignment=diag.alignment,
    )
    # 모든 word 가 정확 — 한글 재구성이 모호해도(예: 계세요→걔새요) 음소는 맞다.
    assert all(r.isCorrect for r in results), [
        (r.original, r.userPronunciation, r.isCorrect) for r in results
    ]
    assert all(r.notice is None for r in results)
    assert all(r.feedback == [] for r in results)


def test_issue2_phoneme_mismatch_without_feedback_flips_iscorrect():
    """음소 정렬에 mismatch op 가 있으면 feedback 메시지가 없어도 isCorrect=False.

    surface_policy 등으로 진단 메시지가 억제되더라도(diagnosed=[]), 해당 단어의
    canonical 음소에 substitute/delete op 가 걸리면 그 단어는 틀린 것으로 표시.
    한글 비교가 아니라 음소 정렬 기반이라는 점이 핵심.
    """
    text = "달 물"
    g2p = to_g2p_result(text)
    canonical = hangul_to_ksampa(g2p.pronunciation)
    # 둘째 단어 "물"의 종성 ㄹ 탈락 (delete op) — 첫 단어는 정확.
    realized = ["t0", "aa", "ll", "mm", "uu"]
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    # 메시지를 일부러 비워 feedback_items=[] 를 만든다(게이트/정책 억제 모사).
    fb = build_feedback(errors=[], input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=[],  # 진단 메시지 없음
        feedback=fb,
        recognized_text=ksampa_to_hangul(realized),
        alignment=diag.alignment,
    )
    assert len(results) == 2
    # 첫 단어는 음소 일치 → 정확.
    assert results[0].isCorrect is True
    # 둘째 단어는 음소 정렬에 delete op → feedback 이 없어도 틀림.
    assert results[1].isCorrect is False


# ---------------------------------------------------------------------------
# to_drill_pairs: passthrough + dedupe + sort
# ---------------------------------------------------------------------------


def _make_feedback_with_drills(drills: list[DrillPair]) -> FeedbackResult:
    return FeedbackResult(messages=[], highlights=[], drills=drills)


def test_to_drill_pairs_empty_drills():
    """FeedbackResult.drills가 비어 있으면 빈 리스트 반환."""
    fb = _make_feedback_with_drills([])
    assert to_drill_pairs(fb) == []


def test_to_drill_pairs_passthrough_example_words():
    """단일 DrillPair의 example_words가 그대로 통과."""
    fb = _make_feedback_with_drills([
        DrillPair(canonical="ll", realized="nn", example_words=["달·난", "물·문"]),
    ])
    result = to_drill_pairs(fb)
    assert len(result) == 1
    assert result[0].canonical == "ll"
    assert result[0].realized == "nn"
    assert result[0].exampleWords == ["달·난", "물·문"]


def test_to_drill_pairs_dedupe_same_contrast():
    """동일 (canonical, realized) 쌍이 여러 DrillPair로 들어오면 1개로 병합, 단어 중복 제거."""
    fb = _make_feedback_with_drills([
        DrillPair(canonical="ll", realized="nn", example_words=["달·난"]),
        DrillPair(canonical="ll", realized="nn", example_words=["달·난", "물·문"]),  # 달·난 중복
    ])
    result = to_drill_pairs(fb)
    assert len(result) == 1
    # 달·난 중복 없이 2개
    assert result[0].exampleWords == ["달·난", "물·문"]


def test_to_drill_pairs_drop_empty_example_words():
    """example_words가 비어 있는 DrillPair는 결과에서 제외."""
    fb = _make_feedback_with_drills([
        DrillPair(canonical="ll", realized="nn", example_words=[]),
        DrillPair(canonical="k0", realized="ng", example_words=["국·궁"]),
    ])
    result = to_drill_pairs(fb)
    assert len(result) == 1
    assert result[0].canonical == "k0"


def test_to_drill_pairs_sort_by_frequency():
    """example_words 수가 많은 contrast가 앞으로 정렬."""
    fb = _make_feedback_with_drills([
        DrillPair(canonical="k0", realized="ng", example_words=["국·궁"]),               # 1개
        DrillPair(canonical="ll", realized="nn", example_words=["달·난", "물·문", "별·번"]),  # 3개
    ])
    result = to_drill_pairs(fb)
    assert len(result) == 2
    assert result[0].canonical == "ll"  # 3개 → 우선
    assert result[1].canonical == "k0"  # 1개 → 후순위


# ---------------------------------------------------------------------------
# P1.8: PhonemeResult.posterior — asr_posterior surface
# ---------------------------------------------------------------------------


def test_phoneme_results_posterior_propagated():
    """DiagnosedError.asr_posterior가 PhonemeResult.posterior에 매핑된다 (P1.8).

    substitution 오류를 강제로 만들어 asr_posterior 주입 후, 어댑터가
    그 값을 phonemeResults[0].posterior에 올바르게 실어 보내는지 검증.
    """
    from dataclasses import replace
    from bareun_scoring.alignment import AlignOp
    from bareun_scoring.diagnosis import DiagnosedError
    from bareun_common.schemas import FeedbackResult
    from bareun_common.taxonomy import ErrorDomain, ErrorForm, UtteranceType
    from bareun_common.schemas import DiagnosisTags

    # 최소한의 DiagnosedError — substitution, asr_posterior=0.42
    op = AlignOp(op="substitute", canon_idx=0, real_idx=0, canon="ll", realized="nn")
    tags = DiagnosisTags(
        utterance_type=UtteranceType.VALID_ATTEMPT,
        reading_performance=None,
        phonological_process=None,
        error_form=ErrorForm.SUBSTITUTION,
        error_domain=ErrorDomain.SEGMENTAL_CONSONANT,
        l1_signature=None,
        omission_position=None,
        insertion_kind=None,
        consonant_subdomain=None,
        vowel_subdomain=None,
    )
    err = DiagnosedError(op=op, tags=tags, canonical_syllable_index=0, asr_posterior=0.42)

    g2p = to_g2p_result("달")
    fb = FeedbackResult(messages=[], highlights=[], drills=[])
    results = to_word_results(
        input_text="달",
        g2p=g2p,
        diagnosed=[err],
        feedback=fb,
    )
    assert len(results) == 1
    word = results[0]
    assert word.phonemeResults is not None
    assert len(word.phonemeResults) == 1
    pr = word.phonemeResults[0]
    assert pr.posterior == pytest.approx(0.42)


def test_phoneme_results_posterior_none_for_omission():
    """omission 오류(asr_posterior=None)는 posterior=None으로 나온다."""
    from bareun_scoring.alignment import AlignOp
    from bareun_scoring.diagnosis import DiagnosedError
    from bareun_common.schemas import FeedbackResult
    from bareun_common.taxonomy import ErrorDomain, ErrorForm, OmissionPosition, UtteranceType
    from bareun_common.schemas import DiagnosisTags

    op = AlignOp(op="delete", canon_idx=0, real_idx=None, canon="ll", realized=None)
    tags = DiagnosisTags(
        utterance_type=UtteranceType.VALID_ATTEMPT,
        reading_performance=None,
        phonological_process=None,
        error_form=ErrorForm.OMISSION,
        error_domain=ErrorDomain.SEGMENTAL_CONSONANT,
        l1_signature=None,
        omission_position=OmissionPosition.CODA_OMISSION,
        insertion_kind=None,
        consonant_subdomain=None,
        vowel_subdomain=None,
    )
    # asr_posterior is None for omission — no realized phoneme was emitted
    err = DiagnosedError(op=op, tags=tags, canonical_syllable_index=0, asr_posterior=None)

    g2p = to_g2p_result("달")
    fb = FeedbackResult(messages=[], highlights=[], drills=[])
    results = to_word_results(
        input_text="달",
        g2p=g2p,
        diagnosed=[err],
        feedback=fb,
    )
    assert len(results) == 1
    word = results[0]
    assert word.phonemeResults is not None
    pr = word.phonemeResults[0]
    assert pr.posterior is None


# ─────────────────────────────────────────────────────────────────────────────
# H2 hotfix regression suite (BE/Hotfix/feedback-zero-surface).
#
# Production observation 2026-05-19: pronunciation feedback was reported
# as "전혀 안 나옴" — wordResults entries arrived at FE with empty
# ``feedback`` arrays.  Three independent contributing failures:
#
#   1. Heavy-accent L2 utterances crossed the 70% error-rate guard and
#      the WHOLE utterance was dropped (skipped_reason set, errors=[]).
#   2. ``attach_l1_signatures`` silently dropped ``forced_align_score``
#      from the rebuilt DiagnosedError — breaks Track 1 DISTORTION path.
#   3. Skipped utterances surfaced ZERO ``WordFeedback`` (only ``notice``).
#      FE's feedback column was empty when the notice field wasn't
#      surfaced — the user perceives this as "feedback 0건".
#
# These tests pin the new behaviour.
# ─────────────────────────────────────────────────────────────────────────────


def test_h2_heavy_accent_l2_still_surfaces_feedback():
    """8/10 phoneme divergence (>70%) — pre-hotfix wholesale-dropped.

    With the H2 truncation in place (BAREUN_HIGH_ERROR_RATE_TOP_N=5
    default) the utterance MUST keep the top-5 highest-posterior errors
    so the learner still receives surface-level feedback.
    """
    # "안녕하세요" canonical [aa,nn,nn,yv,ng,hh,aa,s0,ee,yo]
    canonical = ["aa", "nn", "nn", "yv", "ng", "hh", "aa", "s0", "ee", "yo"]
    # 8 substitutions — heavy ZH-style accent
    realized = ["oo", "mm", "tt", "yo", "kk", "ph", "oo", "c0", "ii", "yu"]
    posts = [0.95] * len(realized)
    g2p = to_g2p_result("안녕하세요")
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
        realized_posteriors=posts,
    )
    # 1) The truncation must produce a non-empty diagnosis, not a skip.
    assert diag.skipped_reason is None
    assert len(diag.errors) > 0
    fb = build_feedback(
        errors=diag.errors, input_text="안녕하세요", surface_policy="all"
    )
    # 2) Surface policy "all" must produce ≥1 feedback message.
    assert len(fb.messages) >= 1
    # 3) Adapter must propagate it to wordResults.
    results = to_word_results(
        input_text="안녕하세요",
        g2p=g2p,
        diagnosed=diag.errors,
        feedback=fb,
        surface_policy="all",
        recognized_text="옹모뜌꽈프오저이유",
    )
    total_feedback = sum(len(w.feedback) for w in results)
    assert total_feedback >= 1, (
        "production regression: heavy-accent utterance ended with 0 feedback "
        "items — see BE/Hotfix/feedback-zero-surface"
    )


def test_h2_skipped_reason_surfaces_guard_message():
    """Even when the utterance is wholesale-rejected by the guard, the
    notice text must also surface as a WordFeedback so FE's feedback
    column is never empty.
    """
    g2p = to_g2p_result("아")  # canonical too short → guard fires
    diag = diagnose_utterance(
        canonical_phonemes=["aa"],
        realized_phonemes=["aa"],
        realized_timestamps=_ts(["aa"]),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    assert diag.skipped_reason is not None  # guard fired
    fb = build_feedback(errors=[], input_text="아")
    results = to_word_results(
        input_text="아",
        g2p=g2p,
        diagnosed=[],
        feedback=fb,
        skipped_reason=diag.skipped_reason,
    )
    assert len(results) == 1
    # Notice still present.
    assert results[0].notice is not None
    # Feedback ALSO present so the FE feedback column has content.
    assert len(results[0].feedback) >= 1
    assert results[0].feedback[0].content == results[0].notice.message


def test_h2_recognized_text_propagation_does_not_break_skipped_path():
    """Hotfix added recognized_text= to pipeline's to_word_results call.
    Make sure the skipped-reason path still works when recognized_text
    is supplied (it slices per word and the guard message is still on
    word 0).
    """
    g2p = to_g2p_result("안녕하세요")
    results = to_word_results(
        input_text="안녕하세요",
        g2p=g2p,
        diagnosed=[],
        feedback=build_feedback(errors=[], input_text="안녕하세요"),
        skipped_reason="length_deviation",
        recognized_text="안녕",
    )
    assert len(results) == 1
    # recognized_text only had one token, but input has one word — that's
    # the trivial case (no mismatch); userPronunciation should slice it.
    assert results[0].userPronunciation == "안녕"
    # Guard feedback still surfaces.
    assert len(results[0].feedback) >= 1


# ─────────────────────────────────────────────────────────────────────────────
# False-positive safety floor — QA 2026-05-20:
# ASR (beam+LM) 가 학습자의 큰 mismatch 를 canonical 쪽으로 흡수해 diagnosed
# errors=[] 가 되어 "정확해요" 로 통과해버리는 케이스를 막는 마지막 방어선.
#
# Issue-2 fix (2026-05-20): floor 는 더 이상 ksampa_to_hangul 재구성
# (recognized_text) 을 char 단위로 비교하지 않는다 — 그 지표는 ee/ye/we 모음의
# 역변환 모호성(계세요→걔새요)에 속아 정확 발음을 오탐했다. 이제 canonical↔realized
# **음소 정렬**의 mismatch 비율을 본다.
# ─────────────────────────────────────────────────────────────────────────────


def _alignment_for(text: str, realized: list[str]):
    """음소 정렬만 필요할 때 (g2p, alignment) 반환 — diagnosed 는 호출부가 결정."""
    g2p = to_g2p_result(text)
    canonical = hangul_to_ksampa(g2p.pronunciation)
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=g2p.pronunciation,
        rule_traces=g2p.rule_traces,
    )
    return g2p, diag


def test_false_positive_floor_fires_on_large_phoneme_mismatch():
    """diagnosed=[] (게이트가 전부 억제) 인데 음소 정렬은 큰 mismatch —
    safety floor 가 첫 word 를 isCorrect=False 로 뒤집고 notice 부착."""
    text = "좋아하는 음식이 뭐예요"
    # 학습자가 전혀 다른 문장을 읽음 → 음소 정렬 mismatch 비율 높음.
    realized = hangul_to_ksampa("바람 분다 어제 갔어")
    g2p, diag = _alignment_for(text, realized)
    # 정렬에는 mismatch 가 가득하지만, 게이트가 진단을 모두 억제한 상황을 모사:
    # diagnosed=[] 로 호출 → 음소 비교상 모든 word 가 correct 로 시작.
    fb = build_feedback(errors=[], input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=[],
        feedback=fb,
        recognized_text=ksampa_to_hangul(realized),
        alignment=diag.alignment,
    )
    assert len(results) >= 1
    # safety floor 발동 — 첫 word 가 false 로 뒤집히고 notice 부착.
    assert results[0].isCorrect is False
    assert results[0].notice is not None
    assert results[0].notice.type in {"reading_performance", "audio_off_script"}
    assert len(results[0].feedback) >= 1
    assert results[0].feedback[0].type == "발음 재시도"


def test_false_positive_floor_skips_on_perfect_phonemes_despite_ambiguous_recon():
    """ISSUE 2 핵심: 음소가 완벽히 일치하면(=정렬 mismatch 0) recognized_text 의
    한글 역변환이 모호하게 달라져도(계세요→걔새요) floor 가 트리거되지 않고
    isCorrect=True 가 유지된다."""
    # ee/ye 모음으로 인해 round-trip 한글이 달라지는 대표 케이스.
    text = "세계 여행"
    canonical = hangul_to_ksampa(to_g2p_result(text).pronunciation)
    realized = list(canonical)  # 완벽 발음: realized == canonical
    g2p, diag = _alignment_for(text, realized)
    assert len(diag.errors) == 0
    recon = ksampa_to_hangul(realized)
    assert recon != text.replace(" ", "")  # 역변환이 실제로 다르다 (걔/새 등)
    fb = build_feedback(errors=[], input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=diag.errors,
        feedback=fb,
        recognized_text=recon,
        alignment=diag.alignment,
    )
    assert len(results) == 2
    # 역변환 한글이 달라도 음소가 맞으므로 모두 정확.
    assert all(r.isCorrect for r in results)
    assert all(r.notice is None for r in results)
    assert all(r.feedback == [] for r in results)


def test_false_positive_floor_disabled_by_env(monkeypatch):
    """BAREUN_FP_FLOOR_ENABLED=0 → safety floor 비활성, legacy behavior."""
    monkeypatch.setenv("BAREUN_FP_FLOOR_ENABLED", "0")
    text = "좋아하는 음식이 뭐예요"
    realized = hangul_to_ksampa("바람 분다 어제 갔어")
    g2p, diag = _alignment_for(text, realized)
    fb = build_feedback(errors=[], input_text=text)
    results = to_word_results(
        input_text=text,
        g2p=g2p,
        diagnosed=[],
        feedback=fb,
        recognized_text=ksampa_to_hangul(realized),
        alignment=diag.alignment,
    )
    # env 토글은 *utterance-level floor* (notice 부착) 만 끈다. per-word phoneme
    # mismatch 에 의한 isCorrect 판정은 항상 적용되므로, 음소가 크게 다르면 word 는
    # 여전히 isCorrect=False 일 수 있다. 여기서 검증하는 것은 floor 가 비활성이라
    # **notice 가 부착되지 않는다**는 점.
    assert all(w.notice is None for w in results)


# ---------------------------------------------------------------------------
# 음소 단위 비교: K-SAMPA 대신 한글 자모 표시 검증 (display fix, 트랙 DD)
# ---------------------------------------------------------------------------


KSAMPA_TOKENS = {
    "c0", "oo", "k0", "t0", "p0", "s0", "mm", "nn", "ll",
    "kk", "tt", "pp", "ss", "cc", "ch", "kh", "th", "ph",
    "hh", "ng", "aa", "ya", "vv", "yv", "yo", "uu", "yu",
    "xx", "ii", "ee", "ye", "wa", "we", "wv", "wi", "xi",
}


def test_phoneme_results_canonical_is_jamo_not_ksampa():
    """phonemeResults.canonical 이 K-SAMPA 코드가 아니라 한글 자모여야 한다.

    '달' 종성 ㄹ 탈락(OMISSION) → canonical='ll' 대신 'ㄹ'이 표시되어야 한다.
    """
    # '달' 정상 발음: t0 aa ll. 실현: t0 aa (ㄹ 탈락)
    g2p, diag = _diagnose_with_realized("달", ["t0", "aa"])
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달", surface_policy="l1_only")
    results = to_word_results(
        input_text="달", g2p=g2p, diagnosed=enriched, feedback=fb
    )
    word = results[0]
    assert word.phonemeResults is not None

    # canonical 값이 한글 자모여야 한다 (K-SAMPA 코드가 아님).
    for pr in word.phonemeResults:
        canonical = pr.canonical
        assert canonical not in KSAMPA_TOKENS, (
            f"phonemeResults.canonical still contains K-SAMPA token: {canonical!r}"
        )
    # 구체적으로 'll'(ㄹ) → 'ㄹ' 이어야 함.
    assert word.phonemeResults[0].canonical == "ㄹ"


def test_phoneme_results_realized_is_jamo_when_substitution():
    """SUBSTITUTION 오류에서 realized 필드도 한글 자모여야 한다.

    '달' 목표에서 종성 대치(ll→c0) 실현 시나리오.
    canonical='ll' → 'ㄹ', realized='c0' → 'ㅈ'.
    """
    text = "달"
    # 정상 발음: t0 aa ll. 실현: t0 aa c0 (종성 대치 ll→c0)
    realized = ["t0", "aa", "c0"]
    g2p, diag = _diagnose_with_realized(text, realized)
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text=text, surface_policy="l1_only")
    results = to_word_results(
        input_text=text, g2p=g2p, diagnosed=enriched, feedback=fb
    )
    word = results[0]
    assert word.phonemeResults is not None

    for pr in word.phonemeResults:
        assert pr.canonical not in KSAMPA_TOKENS, (
            f"canonical still K-SAMPA: {pr.canonical!r}"
        )
        if pr.realized is not None:
            assert pr.realized not in KSAMPA_TOKENS, (
                f"realized still K-SAMPA: {pr.realized!r}"
            )
