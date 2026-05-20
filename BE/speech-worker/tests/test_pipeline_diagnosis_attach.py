"""WS3 — pipeline._attach_diagnosis_to_word_results unit tests.

The full pipeline pulls an ASR model, so we test the diagnosis-attach
helper in isolation. Inputs: diagnosed errors + adapter-shaped
wordResults. Outputs: wordResults with phonemeResults and feedback
entries that carry classification context.
"""

from __future__ import annotations

from bareun_common.taxonomy import (
    ErrorForm,
    L1Signature,
)
from bareun_scoring.alignment import AlignOp
from bareun_scoring.diagnosis import DiagnosedError, DiagnosisTags, UtteranceType

from app.core.models import (
    WordFeedback,
    WordPronunciationResult,
)
from app.core.pipeline import (
    _attach_diagnosis_to_word_results,
    _syllable_to_word_map,
)


def _err(
    *,
    canon: str | None,
    realized: str | None,
    syllable: int,
    form: ErrorForm,
    signature: L1Signature | None = None,
) -> DiagnosedError:
    op_kind = "substitute"
    if realized is None:
        op_kind = "delete"
    elif canon is None:
        op_kind = "insert"
    op = AlignOp(op=op_kind, canon_idx=0, real_idx=0, canon=canon, realized=realized)
    tags = DiagnosisTags(
        utterance_type=UtteranceType.VALID_ATTEMPT,
        error_form=form,
        l1_signature=signature,
    )
    return DiagnosedError(
        op=op,
        tags=tags,
        canonical_syllable_index=syllable,
    )


def test_syllable_to_word_map_single_word():
    assert _syllable_to_word_map("어머니") == {0: 0, 1: 0, 2: 0}


def test_syllable_to_word_map_multi_word():
    # "어머니가 시장에" → 어:0, 머:1, 니:2, 가:3 (word 0); 시:4, 장:5, 에:6 (word 1)
    out = _syllable_to_word_map("어머니가 시장에")
    assert out == {0: 0, 1: 0, 2: 0, 3: 0, 4: 1, 5: 1, 6: 1}


def test_attach_adds_phoneme_results_per_word():
    """Two errors landing on the first word → bucketed into wordResults[0]."""
    errors = [
        _err(
            canon="vv",
            realized="oo",
            syllable=0,
            form=ErrorForm.SUBSTITUTION,
            signature=L1Signature.ZH_VOWEL_EO_O_MERGER,
        ),
        _err(
            canon="vv",
            realized="oo",
            syllable=1,
            form=ErrorForm.SUBSTITUTION,
            signature=L1Signature.ZH_VOWEL_EO_O_MERGER,
        ),
    ]
    rule_fb1 = WordFeedback(
        type="ㅓ·ㅗ 구분", content="첫 번째 음절의 ㅓ를 ㅗ로 발음하셨어요."
    )
    rule_fb2 = WordFeedback(
        type="ㅓ·ㅗ 구분", content="두 번째 음절의 ㅓ를 ㅗ로 발음하셨어요."
    )
    word_results = [
        WordPronunciationResult(
            original="어머니",
            standardPronunciation="어머니",
            userPronunciation="어머니",
            isCorrect=False,
            feedback=[rule_fb1, rule_fb2],
        )
    ]
    enriched = _attach_diagnosis_to_word_results(
        word_results=word_results,
        input_text="어머니",
        surfaced_errors=errors,
    )
    assert len(enriched) == 1
    word = enriched[0]
    assert word.phonemeResults is not None
    assert len(word.phonemeResults) == 2
    # canonical/realized는 FE "음소 단위 비교" 표시용 한글 자모(raw K-SAMPA 아님).
    # 과거 이 단언이 raw "vv"를 기대해 회귀(k0/ii/yv 노출)를 고정시켰다 — 자모로 교정.
    assert word.phonemeResults[0].canonical == "ㅓ"  # vv → ㅓ
    assert word.phonemeResults[0].realized == "ㅗ"  # oo → ㅗ
    assert word.phonemeResults[0].l1Signature == "ZH_VOWEL_EO_O_MERGER"
    # Feedback also carries the classification (자모로 정규화됨).
    assert word.feedback[0].l1Signature == "ZH_VOWEL_EO_O_MERGER"
    assert word.feedback[0].syllableIndex == 0
    assert word.feedback[0].canonical == "ㅓ"
    assert word.feedback[0].source == "rule"


def test_attach_converts_phonemes_to_jamo_never_raw_ksampa():
    """회귀(2026-05-21): WS3 _attach_diagnosis_to_word_results 가 phonemeResults 를
    raw K-SAMPA(k0/ii/yv …)로 덮어써 FE '음소 단위 비교'에 영문 음소 코드가
    노출되던 버그. canonical/realized 는 한글 자모여야 한다(phoneme-jamo-display
    fix d5c1fef 를 이 두 번째 빌더에도 적용)."""
    errors = [
        _err(canon="k0", realized="t0", syllable=0, form=ErrorForm.SUBSTITUTION),
        _err(canon="ii", realized="yv", syllable=1, form=ErrorForm.SUBSTITUTION),
        _err(canon="p0", realized=None, syllable=2, form=ErrorForm.OMISSION),
    ]
    word_results = [
        WordPronunciationResult(
            original="가나다",
            standardPronunciation="가나다",
            userPronunciation="다댜",
            isCorrect=False,
            feedback=[WordFeedback(type="x", content="y")],
        )
    ]
    out = _attach_diagnosis_to_word_results(
        word_results=word_results,
        input_text="가나다",
        surfaced_errors=errors,
    )
    phs = out[0].phonemeResults
    assert phs is not None and len(phs) == 3
    assert phs[0].canonical == "ㄱ" and phs[0].realized == "ㄷ"  # k0/t0
    assert phs[1].canonical == "ㅣ" and phs[1].realized == "ㅕ"  # ii/yv
    assert phs[2].canonical == "ㅂ" and phs[2].realized is None  # p0 omission
    # 어떤 항목도 raw K-SAMPA 토큰을 그대로 들고 있으면 안 된다.
    raw_tokens = {"k0", "t0", "ii", "yv", "p0", "oo", "vv", "ng"}
    for ph in phs:
        assert ph.canonical not in raw_tokens
        assert ph.realized not in raw_tokens


def test_attach_skips_errors_with_no_syllable():
    """Errors whose canonical_syllable_index is None must not crash and
    must not be bucketed."""
    err = _err(canon="vv", realized="oo", syllable=0, form=ErrorForm.SUBSTITUTION)
    err_no_syl = DiagnosedError(
        op=err.op,
        tags=err.tags,
        canonical_syllable_index=None,
    )
    word_results = [
        WordPronunciationResult(
            original="어",
            standardPronunciation="어",
            userPronunciation="오",
            isCorrect=False,
            feedback=[],
        )
    ]
    out = _attach_diagnosis_to_word_results(
        word_results=word_results,
        input_text="어",
        surfaced_errors=[err_no_syl],
    )
    assert out[0].phonemeResults is None


def test_attach_handles_multi_word_bucketing():
    """Errors land in their respective words based on syllable→word map."""
    errors = [
        _err(canon="vv", realized="oo", syllable=0, form=ErrorForm.SUBSTITUTION),
        _err(
            canon="ng",
            realized=None,
            syllable=4,
            form=ErrorForm.OMISSION,
            signature=L1Signature.VI_CODA_OBSTRUENT_GLOTTAL,
        ),
    ]
    fb1 = WordFeedback(type="모음 발음", content="ㅓ→ㅗ")
    fb2 = WordFeedback(type="종성 폐쇄음", content="종성 탈락")
    word_results = [
        WordPronunciationResult(
            original="어머니가",
            standardPronunciation="어머니가",
            userPronunciation="오머니가",
            isCorrect=False,
            feedback=[fb1],
        ),
        WordPronunciationResult(
            original="시장에",
            standardPronunciation="시장에",
            userPronunciation="시자에",
            isCorrect=False,
            feedback=[fb2],
        ),
    ]
    out = _attach_diagnosis_to_word_results(
        word_results=word_results,
        input_text="어머니가 시장에",
        surfaced_errors=errors,
    )
    assert out[0].phonemeResults is not None
    assert len(out[0].phonemeResults) == 1
    assert out[0].phonemeResults[0].syllableIndex == 0
    assert out[1].phonemeResults is not None
    assert len(out[1].phonemeResults) == 1
    assert out[1].phonemeResults[0].syllableIndex == 4
    assert out[1].phonemeResults[0].l1Signature == "VI_CODA_OBSTRUENT_GLOTTAL"
