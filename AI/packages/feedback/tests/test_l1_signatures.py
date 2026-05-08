"""L1 signature matcher tests.

Each test mirrors a worked example from
``docs/음운변화, 조음장애 유형 정의.md`` Part II-C.
"""

from __future__ import annotations

from bareun_common.schemas import PhonemeTimestamp
from bareun_common.taxonomy import L1, L1Signature
from bareun_scoring.diagnosis import diagnose_utterance

from bareun_feedback.l1_signatures import (
    PROSODIC_SIGNATURES_NOT_MATCHED,
    attach_l1_signatures,
    match_l1_signature,
)


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


def _diagnose(canonical, realized, pron):
    return diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=pron,
        rule_traces=[],
    )


# ---------- VI ----------


def test_vi_coda_liquid_loss_omission():
    """달 → [tan]: 종성 ㄹ 탈락은 VI의 결정적 신호."""
    diag = _diagnose(["t0", "aa", "ll"], ["t0", "aa"], "달")
    err = diag.errors[0]
    assert match_l1_signature(err, L1.VI) == L1Signature.VI_CODA_LIQUID_LOSS


def test_vi_coda_liquid_loss_substitution_to_nasal():
    """달 → [tan]: ㄹ → ㄴ."""
    diag = _diagnose(["t0", "aa", "ll"], ["t0", "aa", "nn"], "달")
    err = diag.errors[0]
    assert match_l1_signature(err, L1.VI) == L1Signature.VI_CODA_LIQUID_LOSS


def test_vi_tense_consonant_failure():
    """ㄲ → ㄱ."""
    diag = _diagnose(["kk", "uu", "ll"], ["k0", "uu", "ll"], "꿀")
    err = diag.errors[0]
    assert match_l1_signature(err, L1.VI) == L1Signature.VI_TENSE_CONSONANT_FAILURE


def test_vi_diphthong_ui_failure():
    """의사 → 이사. canonical xi → realized ii."""
    diag = _diagnose(["xi", "s0", "aa"], ["ii", "s0", "aa"], "의사")
    err = diag.errors[0]
    assert match_l1_signature(err, L1.VI) == L1Signature.VI_DIPHTHONG_UI_FAILURE


def test_vi_coda_nasal_merger():
    """종성 ㄴ → ㅇ."""
    diag = _diagnose(["s0", "aa", "nn"], ["s0", "aa", "ng"], "산")
    err = diag.errors[0]
    assert match_l1_signature(err, L1.VI) == L1Signature.VI_CODA_NASAL_MERGER


# ---------- ZH ----------


def test_zh_eo_o_merger():
    """어머니 → 오모니. canonical ㅓ → realized ㅗ."""
    diag = _diagnose(["vv", "mm", "vv", "nn", "ii"],
                     ["oo", "mm", "oo", "nn", "ii"], "어머니")
    err = diag.errors[0]
    assert match_l1_signature(err, L1.ZH) == L1Signature.ZH_VOWEL_EO_O_MERGER


def test_zh_eu_u_merger():
    """그림 → 구림."""
    diag = _diagnose(["k0", "xx", "ll", "ii", "mm"],
                     ["k0", "uu", "ll", "ii", "mm"], "그림")
    err = diag.errors[0]
    assert match_l1_signature(err, L1.ZH) == L1Signature.ZH_VOWEL_EU_U_MERGER


def test_zh_laryngeal_3way():
    """가구 → 카구. canonical k0 → realized kh, both onset."""
    diag = _diagnose(["k0", "aa", "k0", "uu"],
                     ["kh", "aa", "k0", "uu"], "가구")
    err = diag.errors[0]
    assert match_l1_signature(err, L1.ZH) == L1Signature.ZH_LARYNGEAL_3WAY_CONFUSION


def test_zh_coda_obstruent_loss():
    """한국 → [hangu]. 종성 ㄱ 탈락."""
    diag = _diagnose(["hh", "aa", "nn", "k0", "uu", "k0"],
                     ["hh", "aa", "nn", "k0", "uu"], "한국")
    err = diag.errors[0]
    assert match_l1_signature(err, L1.ZH) == L1Signature.ZH_CODA_OBSTRUENT_LOSS


# ---------- JA ----------


def test_ja_vowel_epenthesis():
    """책 → tÉʰÉkɯ. INSERTION + realized=xx."""
    diag = _diagnose(["ch", "ee", "k0"], ["ch", "ee", "k0", "xx"], "책")
    err = diag.errors[0]
    assert match_l1_signature(err, L1.JA) == L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE


def test_ja_sibilant_tense_confusion():
    """비싸요 → 비사요. ㅆ → ㅅ."""
    diag = _diagnose(
        ["p0", "ii", "ss", "aa", "yo"],
        ["p0", "ii", "s0", "aa", "yo"],
        "비싸요",
    )
    target = next(e for e in diag.errors if e.op.canon == "ss")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_SIBILANT_TENSE_CONFUSION


def test_ja_glide_drop():
    """야구장 → 아구장. canonical ya → realized aa."""
    diag = _diagnose(
        ["ya", "k0", "uu", "c0", "aa", "ng"],
        ["aa", "k0", "uu", "c0", "aa", "ng"],
        "야구장",
    )
    target = next(e for e in diag.errors if e.op.canon == "ya")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_GLIDE_DROP


# ---------- Negative / cross-L1 ----------


def test_no_match_returns_none():
    """ZH 학습자가 ㅎ을 ㅋ로 발음 (laryngeal slot이지만 패턴 불일치)."""
    diag = _diagnose(
        ["hh", "aa", "nn", "uu", "ll"],
        ["k0", "aa", "nn", "uu", "ll"],
        "하늘",
    )
    err = diag.errors[0]
    # hh는 ZH_LARYNGEAL_3WAY 트리플렛 멤버가 아님 → 패턴 매칭 실패.
    assert match_l1_signature(err, L1.ZH) is None


def test_attach_l1_signatures_fills_in_tags():
    diag = _diagnose(["t0", "aa", "ll"], ["t0", "aa"], "달")
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    assert enriched[0].tags.l1_signature == L1Signature.VI_CODA_LIQUID_LOSS


def test_attach_preserves_unmatched_errors():
    diag = _diagnose(
        ["hh", "aa", "nn", "uu", "ll"],
        ["k0", "aa", "nn", "uu", "ll"],
        "하늘",
    )
    enriched = attach_l1_signatures(diag.errors, L1.ZH)
    assert enriched[0].tags.l1_signature is None
    # other tags preserved
    assert enriched[0].tags.error_form == diag.errors[0].tags.error_form


def test_prosodic_signatures_marked_unmatchable():
    """ZH/JA/VI prosodic signatures must not surface from segment-only data."""
    assert L1Signature.ZH_TONAL_INTERFERENCE in PROSODIC_SIGNATURES_NOT_MATCHED
    assert L1Signature.JA_MORA_TIMING in PROSODIC_SIGNATURES_NOT_MATCHED
    assert L1Signature.VI_TONAL_INTERFERENCE in PROSODIC_SIGNATURES_NOT_MATCHED


def test_specificity_picks_more_specific_pattern():
    """경음 → 평음 in onset position: VI_TENSE_CONSONANT_FAILURE (specific=5)
    must beat the catch-all 3-way confusion that doesn't exist for VI but
    if hypothetically present should lose. Here we just confirm tense
    failure is what fires."""
    diag = _diagnose(
        ["oo", "pp", "aa", "k0", "aa"],
        ["oo", "p0", "aa", "k0", "aa"],
        "오빠가",
    )
    target = next(e for e in diag.errors if e.op.canon == "pp")
    assert match_l1_signature(target, L1.VI) == L1Signature.VI_TENSE_CONSONANT_FAILURE
