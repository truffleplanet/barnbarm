"""End-to-end diagnosis tests.

Each test fixture mirrors a worked example from
``docs/음운변화, 조음장애 유형 정의.md`` Part III.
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
from bareun_scoring.diagnosis import diagnose_utterance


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
