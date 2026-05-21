"""End-to-end diagnosis tests.

Each test fixture mirrors a worked example from
``docs/taxonomy/음운변화, 조음장애 유형 정의.md`` Part III.
"""

from __future__ import annotations

from bareun_common.schemas import PhonemeTimestamp, RuleTrace
from bareun_common.taxonomy import (
    ConsonantSubdomain,
    ErrorDomain,
    ErrorForm,
    InsertionKind,
    PhonologicalProcess,
    UtteranceType,
    VowelSubdomain,
)
from bareun_scoring.diagnosis import _is_nonapplication_op, diagnose_utterance


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    """Build evenly-spaced 0.05s timestamps matching ``seq`` length."""
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


def test_perfect_utterance_has_no_errors():
    canon = ["k0", "uu", "ng", "mm", "uu", "ll"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=canon,
        realized_timestamps=_ts(canon),
        canonical_pronunciation="궁물",
        rule_traces=[],
    )
    assert diag.errors == []
    assert diag.events == []


def test_consonant_substitution_3way_confusion():
    """학습자: 한국 → [hangukh]. canonical k0 → realized kh: same triplet."""
    canon = ["hh", "aa", "nn", "k0", "uu", "k0"]
    real = ["hh", "aa", "nn", "kh", "uu", "k0"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="한국",
        rule_traces=[],
    )
    assert len(diag.errors) == 1
    e = diag.errors[0]
    assert e.tags.error_form == ErrorForm.SUBSTITUTION
    assert e.tags.error_domain == ErrorDomain.SEGMENTAL_CONSONANT
    assert e.tags.consonant_subdomain == ConsonantSubdomain.LARYNGEAL_3WAY
    assert e.tags.utterance_type == UtteranceType.VALID_ATTEMPT


def test_vowel_substitution_eo_to_o_merger():
    """ZH/JA의 ㅓ→ㅗ 병합."""
    canon = ["vv", "mm", "vv", "nn", "ii"]
    real = ["oo", "mm", "oo", "nn", "ii"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="어머니",
        rule_traces=[],
    )
    sub_errors = [e for e in diag.errors if e.tags.error_form == ErrorForm.SUBSTITUTION]
    assert len(sub_errors) == 2
    for e in sub_errors:
        assert e.tags.error_domain == ErrorDomain.SEGMENTAL_VOWEL
        assert e.tags.vowel_subdomain == VowelSubdomain.MONOPHTHONG


def test_coda_consonant_omission():
    """학습자가 종성 ㄹ을 떨어뜨림."""
    canon = ["t0", "aa", "ll"]
    real = ["t0", "aa"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
    )
    assert len(diag.errors) == 1
    e = diag.errors[0]
    assert e.tags.error_form == ErrorForm.OMISSION
    assert e.tags.error_domain == ErrorDomain.SEGMENTAL_CONSONANT
    assert e.tags.omission_position is not None  # CODA_OMISSION default


def test_japanese_vowel_epenthesis():
    """JA: 책 → tÉʰÉkɯ — 종성 ㄱ 뒤에 모음 ɯ(=xx in K-SAMPA) 첨가."""
    canon = ["ch", "ee", "k0"]
    real = ["ch", "ee", "k0", "xx"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="책",
        rule_traces=[],
    )
    assert len(diag.errors) == 1
    e = diag.errors[0]
    assert e.tags.error_form == ErrorForm.INSERTION
    assert e.tags.error_domain == ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE
    assert e.tags.insertion_kind == InsertionKind.VOWEL_EPENTHESIS


def test_rule_nonapplication_nasalization_overrides_segmental_tag():
    """국물 → 학습자가 [국물]로 발음 (canonical 표면형 [궁물]).

    canonical_phonemes는 발음형 ([궁물]). RuleTrace는 NASALIZATION이
    [국] → [궁] 위치(0번 글자)에 적용됨을 알려준다.
    학습자가 [k0 uu k0 mm uu ll]을 산출하면 첫 ng vs k0 차이가 잡히고,
    그 자리는 NASALIZATION이 적용됐어야 할 자리이므로
    PHONOLOGICAL_RULE_NONAPPLICATION으로 태그된다.
    """
    canon = ["k0", "uu", "ng", "mm", "uu", "ll"]  # 궁물
    real = ["k0", "uu", "k0", "mm", "uu", "ll"]  # 국물 (비음화 미적용)
    rule_traces = [
        RuleTrace(
            rule_id=PhonologicalProcess.NASALIZATION.value,
            name="비음화",
            before="국물",
            after="궁물",
            char_span=(0, 1),  # first char "궁" was changed
        )
    ]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="궁물",
        rule_traces=rule_traces,
    )
    assert len(diag.errors) == 1
    e = diag.errors[0]
    assert e.tags.error_form == ErrorForm.SUBSTITUTION
    assert e.tags.error_domain == ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION
    assert e.tags.phonological_process == PhonologicalProcess.NASALIZATION


def test_count_changing_rule_substitution_is_segmental_not_nonapplication():
    """좋아하는 → 뭐아하는: ㅎ탈락(삭제형)을 치환 오류에 오태깅하면 안 된다.

    g2p("좋아하는") 표면형은 [조아하는], canonical K-SAMPA =
    [c0 oo aa hh aa nn xx nn] (좋의 받침 ㅎ은 *이미* 탈락; 남은 hh는 3음절 '하'의
    초성 ㅎ). RuleTrace 는 H_DELETION 이 0번 글자(좋)에 적용됐다고 알려주고,
    그 char_span 은 살아남은 c0(0)·oo(1) 위에 투영된다.

    학습자가 [뭐아하는] = [mm wv aa hh aa nn xx nn] 을 산출하면 c0→mm, oo→wv
    두 개의 진짜 치환 오류가 잡힌다. 삭제형 규칙(ㅎ탈락)의 미적용은 *삭제된
    음소를 학습자가 유지*하는 것(realized 쪽 INSERTION)으로만 나타날 수 있으므로,
    살아남은 이웃 음소의 치환은 ㅎ탈락과 무관한 평범한 분절음 치환이어야 한다.
    """
    canon = ["c0", "oo", "aa", "hh", "aa", "nn", "xx", "nn"]  # 조아하는
    real = ["mm", "wv", "aa", "hh", "aa", "nn", "xx", "nn"]  # 뭐아하는
    rule_traces = [
        RuleTrace(
            rule_id=PhonologicalProcess.H_DELETION.value,
            name="ㅎ 탈락",
            before="좋아하는",
            after="조아하는",
            char_span=(0, 1),  # 좋 → 조 (받침 ㅎ 탈락)
        )
    ]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="조아하는",
        rule_traces=rule_traces,
    )
    subs = [e for e in diag.errors if e.tags.error_form == ErrorForm.SUBSTITUTION]
    assert len(subs) == 2
    by_canon = {e.op.canon: e for e in subs}
    assert set(by_canon) == {"c0", "oo"}

    # Neither error may be tagged as ㅎ탈락 non-application.
    for e in subs:
        assert e.tags.error_domain != ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION
        assert e.tags.phonological_process != PhonologicalProcess.H_DELETION
        assert e.tags.phonological_process is None

    # c0→mm is a consonant substitution; oo→wv is a vowel substitution.
    assert by_canon["c0"].tags.error_domain == ErrorDomain.SEGMENTAL_CONSONANT
    assert by_canon["oo"].tags.error_domain == ErrorDomain.SEGMENTAL_VOWEL


def test_count_changing_cluster_simplification_substitution_is_segmental():
    """자음군 단순화(삭제형)도 살아남은 음소 치환을 NONAPPLICATION 으로 보지 않는다.

    값[갑] — 겹받침 ㅂㅅ 중 ㅅ 탈락 후 canonical = [k0 aa pp].
    학습자가 초성을 [t0]로 잘못 내면(닶 비슷) t0 치환은 자음군 단순화와 무관한
    분절음 치환이어야 한다.
    """
    canon = ["k0", "aa", "pp"]  # 갑
    real = ["t0", "aa", "pp"]  # 닶-류 초성 치환
    rule_traces = [
        RuleTrace(
            rule_id=PhonologicalProcess.CLUSTER_SIMPLIFICATION.value,
            name="자음군 단순화",
            before="값",
            after="갑",
            char_span=(0, 1),
        )
    ]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="갑",
        rule_traces=rule_traces,
    )
    subs = [e for e in diag.errors if e.tags.error_form == ErrorForm.SUBSTITUTION]
    assert len(subs) == 1
    assert subs[0].tags.error_domain == ErrorDomain.SEGMENTAL_CONSONANT
    assert subs[0].tags.phonological_process is None


def test_is_nonapplication_op_classifies_process_classes():
    """count-changing vs count-preserving 규칙 분류 단위 검증.

    - count-preserving (비음화/유음화/구개음화/경음화/연음/평파열음화):
      어떤 op (치환/누락) 든 미적용으로 인정.
    - count-changing 삭제형 (ㅎ탈락/자음군 단순화/격음화): INSERTION 만 미적용.
    - count-changing 첨가형 (ㄴ첨가): OMISSION(delete) 만 미적용.
    """
    proc_enum = PhonologicalProcess
    # count-preserving — all op kinds remain eligible
    for proc in (
        proc_enum.NASALIZATION,
        proc_enum.LATERALIZATION,
        proc_enum.PALATALIZATION,
        proc_enum.CODA_NEUTRALIZATION,
        proc_enum.RESYLLABIFICATION,
        proc_enum.TENSIFICATION_OBSTRUENT,
    ):
        assert _is_nonapplication_op(proc, "substitute") is True
        assert _is_nonapplication_op(proc, "delete") is True
        assert _is_nonapplication_op(proc, "insert") is True

    # count-changing, deletion-type — only the kept phoneme (insert) qualifies
    for proc in (
        proc_enum.H_DELETION,
        proc_enum.CLUSTER_SIMPLIFICATION,
        proc_enum.ASPIRATION,
    ):
        assert _is_nonapplication_op(proc, "substitute") is False
        assert _is_nonapplication_op(proc, "delete") is False
        assert _is_nonapplication_op(proc, "insert") is True

    # count-changing, insertion-type — only the dropped phoneme (delete) qualifies
    assert _is_nonapplication_op(proc_enum.N_INSERTION, "substitute") is False
    assert _is_nonapplication_op(proc_enum.N_INSERTION, "insert") is False
    assert _is_nonapplication_op(proc_enum.N_INSERTION, "delete") is True


def test_syllable_index_attached_to_each_error():
    canon = ["t0", "aa", "ll", "k0", "ii"]  # 달기
    real = ["t0", "aa", "k0", "ii"]  # ㄹ 탈락
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달기",
        rule_traces=[],
    )
    assert len(diag.errors) == 1
    # ㄹ is at syllable index 0 ("달").
    assert diag.errors[0].canonical_syllable_index == 0


def test_event_stream_matches_error_count():
    canon = ["k0", "uu", "ng", "mm", "uu", "ll"]
    real = ["k0", "uu", "k0", "mm", "uu", "ll"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="궁물",
        rule_traces=[],
    )
    assert len(diag.events) == 1
    assert diag.events[0].type == "substitution"
    assert diag.events[0].canonical == "ng"
    assert diag.events[0].realized == "k0"
