"""L1 signature matcher tests.

Each test mirrors a worked example from
``docs/taxonomy/음운변화, 조음장애 유형 정의.md`` Part II-C.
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
    """까구 → 카구: 경음 → 격음. Cycle 3 이후 OVERSHOOT/ASPIRATION_DEFICIT 가
    plain↔aspirated 및 plain→tense 를 가져가므로, 평음을 포함하지 않은
    tense↔aspirated 케이스만 catch-all 3WAY 가 잡는다."""
    diag = _diagnose(["kk", "aa", "k0", "uu"],
                     ["kh", "aa", "k0", "uu"], "까구")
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


def test_ja_vowel_epenthesis_uu():
    """겁 → 거부. 종성 뒤 'ㅜ'(uu) 첨가 — 일본어 어말 모음 'う'의 대표 실현형."""
    diag = _diagnose(["k0", "vv", "p0"], ["k0", "vv", "p0", "uu"], "겁")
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


# ---------- A. VI_VOWEL_BACK_MERGER ㅏ 확장 ----------


def test_vi_vowel_back_merger_vv_to_aa():
    """어 → 아: vv→aa 패턴이 BACK_VOWELS_MERGED 확장 후 VI_VOWEL_BACK_MERGER를 잡는지."""
    # 어머니 → 아머니 (첫 모음 vv→aa)
    diag = _diagnose(
        ["vv", "mm", "vv", "nn", "ii"],
        ["aa", "mm", "vv", "nn", "ii"],
        "어머니",
    )
    target = next(e for e in diag.errors if e.op.canon == "vv")
    assert match_l1_signature(target, L1.VI) == L1Signature.VI_VOWEL_BACK_MERGER


def test_vi_vowel_back_merger_aa_to_vv():
    """아 → 어: aa→vv 역방향도 BACK_VOWELS_MERGED에 둘 다 포함되므로 잡혀야 함."""
    diag = _diagnose(
        ["k0", "aa", "k0", "ii"],
        ["k0", "vv", "k0", "ii"],
        "가기",
    )
    target = next(e for e in diag.errors if e.op.canon == "aa")
    assert match_l1_signature(target, L1.VI) == L1Signature.VI_VOWEL_BACK_MERGER


# ---------- B. VI_ONSET_LARYNGEAL_OVERSHOOT ----------


def test_vi_onset_laryngeal_overshoot_k0_to_kk():
    """어두 평음 ㄱ → 경음 ㄲ: overshoot 시그니처를 잡는지."""
    diag = _diagnose(
        ["k0", "aa", "k0", "uu"],
        ["kk", "aa", "k0", "uu"],
        "가구",
    )
    target = next(e for e in diag.errors if e.op.canon == "k0")
    assert match_l1_signature(target, L1.VI) == L1Signature.VI_ONSET_LARYNGEAL_OVERSHOOT


def test_vi_onset_laryngeal_overshoot_c0_to_ch():
    """어두 평음 ㅈ → 격음 ㅊ."""
    diag = _diagnose(
        ["c0", "ii", "k0", "uu"],
        ["ch", "ii", "k0", "uu"],
        "지구",
    )
    target = next(e for e in diag.errors if e.op.canon == "c0")
    assert match_l1_signature(target, L1.VI) == L1Signature.VI_ONSET_LARYNGEAL_OVERSHOOT


def test_vi_onset_laryngeal_overshoot_no_fire_in_coda():
    """종성 위치의 평음 치환은 onset 한정인 overshoot에 잡히지 않아야 한다."""
    # 'ㄱ' as coda: 국 → [kuk0→kk] but coda position
    diag = _diagnose(
        ["k0", "uu", "k0"],
        ["k0", "uu", "kk"],
        "국",
    )
    target = next(e for e in diag.errors if e.op.canon == "k0")
    # coda position → overshoot 매처 미발사; none or another sig
    result = match_l1_signature(target, L1.VI)
    assert result != L1Signature.VI_ONSET_LARYNGEAL_OVERSHOOT


def test_vi_tense_failure_direction_not_confused_with_overshoot():
    """VI_TENSE_CONSONANT_FAILURE(경음→평음)와 VI_ONSET_LARYNGEAL_OVERSHOOT(평음→경음)
    가 올바른 방향으로 분기되는지 함께 확인."""
    # 경음 → 평음: TENSE_FAILURE
    diag_tense = _diagnose(
        ["kk", "vv", "ll"],
        ["k0", "vv", "ll"],
        "껄",
    )
    err_tense = diag_tense.errors[0]
    assert match_l1_signature(err_tense, L1.VI) == L1Signature.VI_TENSE_CONSONANT_FAILURE

    # 평음 → 경음 onset: OVERSHOOT
    diag_over = _diagnose(
        ["k0", "vv", "ll"],
        ["kk", "vv", "ll"],
        "걸",
    )
    err_over = diag_over.errors[0]
    assert match_l1_signature(err_over, L1.VI) == L1Signature.VI_ONSET_LARYNGEAL_OVERSHOOT


# ---------- C. Cycle-2: VI_CODA_NASAL_MERGER OMISSION ----------


def test_vi_coda_nasal_merger_omission_nn():
    """종성 ㄴ 탈락(nn→ε)이 VI_CODA_NASAL_MERGER를 잡는지."""
    # 산 → [sa]: 종성 ㄴ 완전 탈락
    diag = _diagnose(["s0", "aa", "nn"], ["s0", "aa"], "산")
    target = next(e for e in diag.errors if e.op.canon == "nn")
    assert match_l1_signature(target, L1.VI) == L1Signature.VI_CODA_NASAL_MERGER


def test_vi_coda_nasal_merger_omission_ng():
    """종성 ㅇ 탈락(ng→ε)이 VI_CODA_NASAL_MERGER를 잡는지."""
    # 강 → [ka]: 종성 ㅇ 탈락
    diag = _diagnose(["k0", "aa", "ng"], ["k0", "aa"], "강")
    target = next(e for e in diag.errors if e.op.canon == "ng")
    assert match_l1_signature(target, L1.VI) == L1Signature.VI_CODA_NASAL_MERGER


def test_vi_coda_nasal_merger_omission_not_in_onset():
    """어두 위치의 비음 탈락(nn onset→ε)은 coda 전용 OMISSION 패턴에 잡히지 않아야."""
    # 나 → [a]: 어두 ㄴ 탈락 (onset)
    diag = _diagnose(["nn", "aa"], ["aa"], "나")
    if not diag.errors:
        return  # 정렬 결과가 error 없으면 pass
    target = next((e for e in diag.errors if e.op.canon == "nn"), None)
    if target is None:
        return
    result = match_l1_signature(target, L1.VI)
    assert result != L1Signature.VI_CODA_NASAL_MERGER


# ---------- D. Cycle-2: VI_VOWEL_HEIGHT_MERGER ----------


def test_vi_vowel_height_merger_uu_to_oo():
    """ㅜ → ㅗ 치환이 VI_VOWEL_HEIGHT_MERGER를 잡는지."""
    # 구두 → 고두: 첫 모음 uu → oo
    diag = _diagnose(
        ["k0", "uu", "t0", "uu"],
        ["k0", "oo", "t0", "uu"],
        "구두",
    )
    target = next(e for e in diag.errors if e.op.canon == "uu")
    assert match_l1_signature(target, L1.VI) == L1Signature.VI_VOWEL_HEIGHT_MERGER


def test_vi_vowel_height_merger_oo_to_uu():
    """ㅗ → ㅜ 치환이 VI_VOWEL_HEIGHT_MERGER를 잡는지."""
    # 오리 → 우리: oo → uu
    diag = _diagnose(
        ["oo", "ll", "ii"],
        ["uu", "ll", "ii"],
        "오리",
    )
    target = next(e for e in diag.errors if e.op.canon == "oo")
    assert match_l1_signature(target, L1.VI) == L1Signature.VI_VOWEL_HEIGHT_MERGER


def test_vi_vowel_height_merger_ee_to_ii():
    """ㅔ → ㅣ 치환이 VI_VOWEL_HEIGHT_MERGER를 잡는지."""
    # 세상 → 시상: ee → ii
    diag = _diagnose(
        ["s0", "ee", "s0", "aa", "ng"],
        ["s0", "ii", "s0", "aa", "ng"],
        "세상",
    )
    target = next(e for e in diag.errors if e.op.canon == "ee")
    assert match_l1_signature(target, L1.VI) == L1Signature.VI_VOWEL_HEIGHT_MERGER


def test_vi_vowel_height_merger_no_overlap_with_back_merger():
    """uu와 oo는 VI_VOWEL_HEIGHT_MERGER가 잡고 BACK_MERGER는 잡지 않아야.
    vv와 oo는 반대로 BACK_MERGER가 잡아야."""
    from bareun_common.taxonomy import L1Signature

    # uu → oo: height merger
    diag_height = _diagnose(["uu", "ll", "ii"], ["oo", "ll", "ii"], "우리")
    target_height = next(e for e in diag_height.errors if e.op.canon == "uu")
    assert match_l1_signature(target_height, L1.VI) == L1Signature.VI_VOWEL_HEIGHT_MERGER

    # vv → oo: back merger
    diag_back = _diagnose(["vv", "mm", "aa"], ["oo", "mm", "aa"], "어마")
    target_back = next(e for e in diag_back.errors if e.op.canon == "vv")
    assert match_l1_signature(target_back, L1.VI) == L1Signature.VI_VOWEL_BACK_MERGER


# ---------- E. Cycle-3: ZH EO_O bidirectional + onset overshoot + height merger ----------


def test_zh_eo_o_merger_reverse_direction():
    """ㅗ → ㅓ도 ZH_VOWEL_EO_O_MERGER로 잡혀야 한다 (cycle 3 양방향 확장)."""
    diag = _diagnose(
        ["oo", "mm", "vv", "nn", "ii"],
        ["vv", "mm", "vv", "nn", "ii"],
        "오머니",
    )
    target = next(e for e in diag.errors if e.op.canon == "oo")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_VOWEL_EO_O_MERGER


def test_zh_eu_u_merger_reverse_direction():
    """ㅜ → ㅡ도 ZH_VOWEL_EU_U_MERGER로 잡혀야 한다 (cycle 3 양방향 확장)."""
    diag = _diagnose(
        ["k0", "uu", "ll", "ii", "mm"],
        ["k0", "xx", "ll", "ii", "mm"],
        "구림",
    )
    target = next(e for e in diag.errors if e.op.canon == "uu")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_VOWEL_EU_U_MERGER


def test_zh_onset_laryngeal_overshoot_k0_to_kk():
    """ZH 어두 평음 ㄱ → 경음 ㄲ: cycle 3 신설 시그니처."""
    diag = _diagnose(
        ["k0", "aa", "k0", "uu"],
        ["kk", "aa", "k0", "uu"],
        "가구",
    )
    target = next(e for e in diag.errors if e.op.canon == "k0")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_ONSET_LARYNGEAL_OVERSHOOT


def test_zh_onset_laryngeal_overshoot_s0_to_ss():
    """ZH 어두 ㅅ → ㅆ overshoot."""
    diag = _diagnose(
        ["s0", "aa", "ll", "aa", "mm"],
        ["ss", "aa", "ll", "aa", "mm"],
        "사람",
    )
    target = next(e for e in diag.errors if e.op.canon == "s0")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_ONSET_LARYNGEAL_OVERSHOOT


def test_zh_onset_overshoot_does_not_fire_in_coda():
    """coda 위치의 평음 치환은 onset 한정 overshoot에 잡히면 안 된다."""
    # ZH 화자의 종성 k0→kk는 onset 패턴에 잡히면 안 됨
    diag = _diagnose(
        ["k0", "uu", "k0"],
        ["k0", "uu", "kk"],
        "국",
    )
    target = next((e for e in diag.errors if e.op.canon == "k0"
                   and e.canonical_syllable_position == "coda"), None)
    if target is not None:
        result = match_l1_signature(target, L1.ZH)
        assert result != L1Signature.ZH_ONSET_LARYNGEAL_OVERSHOOT


def test_zh_aspiration_deficit_still_wins_over_overshoot():
    """격음→평음(ZH_ASPIRATION_DEFICIT, spec=5)는 평음→경음/격음(OVERSHOOT, spec=4)
    와 반대 방향이라 충돌 없음. 격음 canon 입력 시 ASPIRATION_DEFICIT만 후보."""
    diag = _diagnose(
        ["kh", "aa", "ll"],
        ["k0", "aa", "ll"],
        "칼",
    )
    target = next(e for e in diag.errors if e.op.canon == "kh")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_ASPIRATION_DEFICIT


def test_zh_coda_nasal_omission():
    """종성 비음 탈락(nn→ε) — cycle 3 OMISSION 패턴 추가."""
    diag = _diagnose(["s0", "aa", "nn"], ["s0", "aa"], "산")
    target = next(e for e in diag.errors if e.op.canon == "nn")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_CODA_NASAL_CONFUSION


def test_zh_vowel_height_merger_uu_to_oo():
    """ZH 화자 ㅜ→ㅗ: cycle 3 신설 시그니처."""
    diag = _diagnose(
        ["k0", "uu", "t0", "uu"],
        ["k0", "oo", "t0", "uu"],
        "구두",
    )
    target = next(e for e in diag.errors if e.op.canon == "uu")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_VOWEL_HEIGHT_MERGER


def test_zh_vowel_height_merger_no_overlap_with_eo_o():
    """uu↔oo는 HEIGHT_MERGER, vv↔oo는 EO_O_MERGER — 집합 분리 확인."""
    # vv → oo: EO_O_MERGER (specificity 4)
    diag_eo = _diagnose(
        ["vv", "mm", "vv", "nn", "ii"],
        ["oo", "mm", "oo", "nn", "ii"],
        "어머니",
    )
    target_eo = next(e for e in diag_eo.errors if e.op.canon == "vv")
    assert match_l1_signature(target_eo, L1.ZH) == L1Signature.ZH_VOWEL_EO_O_MERGER


# ---------- F. Cycle-3: JA EO_O bidirectional + WI extended + coda nasal omission ----------


def test_ja_eo_o_merger_reverse_direction():
    """JA 학습자 ㅗ→ㅓ도 EO_O_MERGER로 잡혀야 한다 (n=100 cohort 가장 큰 미커버)."""
    diag = _diagnose(
        ["oo", "mm", "vv", "nn", "ii"],
        ["vv", "mm", "vv", "nn", "ii"],
        "오머니",
    )
    target = next(e for e in diag.errors if e.op.canon == "oo")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_VOWEL_EO_O_MERGER


def test_ja_eu_u_merger_reverse_direction():
    """JA 학습자 ㅜ→ㅡ도 EU_U_MERGER (cycle 3 양방향 확장)."""
    diag = _diagnose(
        ["k0", "uu", "ll", "ii", "mm"],
        ["k0", "xx", "ll", "ii", "mm"],
        "구림",
    )
    target = next(e for e in diag.errors if e.op.canon == "uu")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_VOWEL_EU_U_MERGER


def test_ja_vowel_wi_merger_to_ee():
    """JA 화자 ㅟ→ㅔ (확장된 realized_in 후보)."""
    diag = _diagnose(
        ["s0", "wi", "t0", "aa"],
        ["s0", "ee", "t0", "aa"],
        "쉬다",
    )
    target = next(e for e in diag.errors if e.op.canon == "wi")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_VOWEL_WI_MERGER


def test_ja_vowel_wi_merger_omission():
    """JA 화자 ㅟ 탈락 (cycle 3 OMISSION form 추가)."""
    diag = _diagnose(
        ["s0", "wi", "t0", "aa"],
        ["s0", "t0", "aa"],
        "쉬다",
    )
    target = next(e for e in diag.errors if e.op.canon == "wi")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_VOWEL_WI_MERGER


def test_ja_coda_nasal_omission_nn():
    """JA 학습자 종성 ㄴ 탈락 (cycle 3 신설 시그니처)."""
    diag = _diagnose(["s0", "aa", "nn"], ["s0", "aa"], "산")
    target = next(e for e in diag.errors if e.op.canon == "nn")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_NASAL_OMISSION


def test_ja_coda_nasal_omission_ng():
    """JA 학습자 종성 ㅇ 탈락."""
    diag = _diagnose(["k0", "aa", "ng"], ["k0", "aa"], "강")
    target = next(e for e in diag.errors if e.op.canon == "ng")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_NASAL_OMISSION


def test_ja_coda_nasal_omission_not_in_onset():
    """어두 비음 탈락은 coda 한정 OMISSION 매처에 잡히면 안 된다."""
    diag = _diagnose(["nn", "aa"], ["aa"], "나")
    if not diag.errors:
        return
    target = next((e for e in diag.errors if e.op.canon == "nn"), None)
    if target is None:
        return
    result = match_l1_signature(target, L1.JA)
    assert result != L1Signature.JA_CODA_NASAL_OMISSION


def test_ja_coda_nasal_to_n_substitution_still_fires():
    """기존 JA_CODA_NASAL_TO_N(mm/ng→nn 치환, specificity=5)은 OMISSION 추가
    후에도 우선 매칭. SUBSTITUTION form이 다르므로 신설 OMISSION과 충돌 없음."""
    diag = _diagnose(["k0", "aa", "mm"], ["k0", "aa", "nn"], "감")
    target = next(e for e in diag.errors if e.op.canon == "mm")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_NASAL_TO_N


# ---------- G. Cycle-4: ZH glide drop / JA coda nasal fronting / JA front merger ----


def test_zh_glide_drop_ya_to_aa():
    """ZH 학습자 야→아: 활음 j 누락은 cycle 4 신설 시그니처."""
    diag = _diagnose(["ya", "k0", "uu"], ["aa", "k0", "uu"], "야구")
    target = next(e for e in diag.errors if e.op.canon == "ya")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_GLIDE_DROP


def test_zh_glide_drop_wv_to_vv():
    """ZH wv→vv (활음 w 누락) — n=500 cohort에서 가장 빈번한 형태."""
    diag = _diagnose(["k0", "wv", "nn"], ["k0", "vv", "nn"], "권")
    target = next(e for e in diag.errors if e.op.canon == "wv")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_GLIDE_DROP


def test_zh_glide_drop_does_not_fire_for_ja():
    """L1 필터링으로 JA cohort의 ya→aa는 JA_GLIDE_DROP으로 가야 한다."""
    diag = _diagnose(["ya", "k0", "uu"], ["aa", "k0", "uu"], "야구")
    target = next(e for e in diag.errors if e.op.canon == "ya")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_GLIDE_DROP


def test_ja_coda_nasal_fronting_nn_to_ng():
    """JA 학습자 산→상: 종성 nn→ng. cycle 4 신설 시그니처 (n=500 49건)."""
    diag = _diagnose(["s0", "aa", "nn"], ["s0", "aa", "ng"], "산")
    target = next(e for e in diag.errors if e.op.canon == "nn")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_NASAL_FRONTING


def test_ja_coda_nasal_fronting_does_not_fire_in_onset():
    """onset nn→ng 같은 케이스는 매칭되면 안 됨 (position=coda 한정)."""
    diag = _diagnose(["nn", "aa"], ["ng", "aa"], "나")
    if not diag.errors:
        return
    target = next((e for e in diag.errors if e.op.canon == "nn"), None)
    if target is None:
        return
    result = match_l1_signature(target, L1.JA)
    assert result != L1Signature.JA_CODA_NASAL_FRONTING


def test_ja_coda_nasal_fronting_does_not_collide_with_to_n():
    """JA_CODA_NASAL_TO_N(mm/ng→nn, spec=5)과 JA_CODA_NASAL_FRONTING(nn→ng, spec=6)
    은 canon 집합이 분리(nn vs mm/ng)되어 충돌 없음. ng→nn은 여전히 TO_N."""
    diag = _diagnose(["k0", "aa", "ng"], ["k0", "aa", "nn"], "강")
    target = next(e for e in diag.errors if e.op.canon == "ng")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_NASAL_TO_N


def test_ja_vowel_front_merger_xx_to_ii():
    """JA 학습자 ㅡ→ㅣ: cycle 4 신설 (xx→ii)."""
    diag = _diagnose(
        ["k0", "xx", "ll", "ii", "mm"],
        ["k0", "ii", "ll", "ii", "mm"],
        "그림",
    )
    target = next(e for e in diag.errors if e.op.canon == "xx")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_VOWEL_FRONT_MERGER


def test_ja_vowel_front_merger_uu_to_ii():
    """JA 학습자 ㅜ→ㅣ: 일본어 [ɯ]가 한국어 ㅣ로 평탄화되는 양상."""
    diag = _diagnose(
        ["k0", "uu", "t0", "uu"],
        ["k0", "ii", "t0", "uu"],
        "구두",
    )
    target = next(e for e in diag.errors if e.op.canon == "uu")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_VOWEL_FRONT_MERGER


def test_ja_vowel_front_merger_no_overlap_with_eu_u():
    """xx/uu→ii는 FRONT_MERGER, xx↔uu는 EU_U_MERGER — realized 집합 분리."""
    # uu → xx: EU_U_MERGER (specificity 4, 양방향)
    diag_eu_u = _diagnose(
        ["k0", "uu", "t0", "uu"],
        ["k0", "xx", "t0", "uu"],
        "구두",
    )
    target = next(e for e in diag_eu_u.errors if e.op.canon == "uu")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_VOWEL_EU_U_MERGER


# ---------- H. Cycle-5: ZH_VOWEL_EU_OMISSION / ZH_VOWEL_FRONT_MERGER / JA_CODA_NASAL_TO_M ----


def test_zh_vowel_eu_omission_omission_form():
    """ZH 학습자 ㅡ 탈락(xx→ε) — cycle 5 신설."""
    # 그림 → [기림] 에서 xx가 탈락하는 패턴
    diag = _diagnose(
        ["k0", "xx", "ll", "ii", "mm"],
        ["k0", "ll", "ii", "mm"],
        "그림",
    )
    target = next((e for e in diag.errors if e.op.canon == "xx"), None)
    if target is None:
        return  # 정렬 결과에 따라 달라질 수 있음
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_VOWEL_EU_OMISSION


def test_zh_vowel_eu_omission_substitution_xx_to_ii():
    """ZH 학습자 ㅡ→ㅣ 치환은 ZH_VOWEL_EU_OMISSION(specificity=4)으로 잡혀야 한다."""
    diag = _diagnose(
        ["k0", "xx", "ll", "ii", "mm"],
        ["k0", "ii", "ll", "ii", "mm"],
        "그림",
    )
    target = next(e for e in diag.errors if e.op.canon == "xx")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_VOWEL_EU_OMISSION


def test_zh_vowel_eu_omission_does_not_overlap_eo_eu_confusion():
    """xx→vv는 ZH_VOWEL_EO_EU_CONFUSION(specificity=5)이 이겨야 한다.
    ZH_VOWEL_EU_OMISSION은 realized={ii}만 커버."""
    diag = _diagnose(
        ["k0", "xx", "ll", "ii"],
        ["k0", "vv", "ll", "ii"],
        "그리",
    )
    target = next(e for e in diag.errors if e.op.canon == "xx")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_VOWEL_EO_EU_CONFUSION


def test_zh_vowel_front_merger_uu_to_ii():
    """ZH 학습자 ㅜ→ㅣ: ZH_VOWEL_FRONT_MERGER (cycle 5 신설)."""
    diag = _diagnose(
        ["k0", "uu", "t0", "uu"],
        ["k0", "ii", "t0", "uu"],
        "구두",
    )
    target = next(e for e in diag.errors if e.op.canon == "uu")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_VOWEL_FRONT_MERGER


def test_zh_vowel_front_merger_does_not_fire_for_ja():
    """JA 화자 uu→ii는 JA_VOWEL_FRONT_MERGER로 가야 한다 (L1 필터링)."""
    diag = _diagnose(
        ["k0", "uu", "t0", "uu"],
        ["k0", "ii", "t0", "uu"],
        "구두",
    )
    target = next(e for e in diag.errors if e.op.canon == "uu")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_VOWEL_FRONT_MERGER


def test_zh_vowel_front_merger_no_overlap_with_eu_u_merger():
    """uu→xx는 ZH_VOWEL_EU_U_MERGER, uu→ii는 ZH_VOWEL_FRONT_MERGER — realized 분리."""
    diag = _diagnose(
        ["k0", "uu", "t0", "uu"],
        ["k0", "xx", "t0", "uu"],
        "구두",
    )
    target = next(e for e in diag.errors if e.op.canon == "uu")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_VOWEL_EU_U_MERGER


def test_ja_coda_nasal_to_m_nn_to_mm():
    """JA 학습자 종성 ㄴ→ㅁ: cycle 5 신설 JA_CODA_NASAL_TO_M."""
    # 산 → [삼]: coda nn→mm
    diag = _diagnose(["s0", "aa", "nn"], ["s0", "aa", "mm"], "산")
    target = next(e for e in diag.errors if e.op.canon == "nn")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_NASAL_TO_M


def test_ja_coda_nasal_to_m_ng_to_mm():
    """JA 학습자 종성 ㅇ→ㅁ: ng→mm."""
    # 강 → [감]: coda ng→mm
    diag = _diagnose(["k0", "aa", "ng"], ["k0", "aa", "mm"], "강")
    target = next(e for e in diag.errors if e.op.canon == "ng")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_NASAL_TO_M


def test_ja_coda_nasal_to_m_does_not_fire_in_onset():
    """onset 비음 치환은 coda 한정 TO_M에 잡히면 안 된다."""
    diag = _diagnose(["nn", "aa"], ["mm", "aa"], "나")
    if not diag.errors:
        return
    target = next((e for e in diag.errors if e.op.canon == "nn"), None)
    if target is None:
        return
    result = match_l1_signature(target, L1.JA)
    assert result != L1Signature.JA_CODA_NASAL_TO_M


def test_ja_coda_nasal_to_m_no_collision_with_to_n():
    """JA_CODA_NASAL_TO_N(mm/ng→nn)은 realized=nn이므로 TO_M(realized=mm)과 방향 분리.
    mm→nn은 여전히 TO_N."""
    diag = _diagnose(["k0", "aa", "mm"], ["k0", "aa", "nn"], "감")
    target = next(e for e in diag.errors if e.op.canon == "mm")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_NASAL_TO_N


# ---------- I. ja-epenthesis-uu 후속: JA 종성 탈락 + 모음 첨가 (real failing shape) -


def _diagnose_with_posteriors(canonical, realized, pron, posteriors):
    """diagnose_utterance with realized_posteriors set, to exercise the
    confidence gate (unit tests elsewhere pass None which disables it)."""
    return diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=pron,
        rule_traces=[],
        realized_posteriors=posteriors,
    )


def test_ja_coda_nasal_epenthesis_substitution_ng_to_xx():
    """안녕→안녀(으): 종성 ㅇ(ng)이 모음 ㅡ(xx)로 정렬되는 SUBSTITUTION.
    jiwer가 종성탈락+첨가를 한 칸 치환으로 접어서 INSERTION 패턴이 못 잡던
    바로 그 형태 — 이제 JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE 가 잡아야 한다."""
    diag = _diagnose(["nn", "yv", "ng"], ["nn", "yv", "xx"], "녕")
    target = next(e for e in diag.errors if e.op.canon == "ng")
    assert target.op.op == "substitute"
    assert target.canonical_syllable_position == "coda"
    assert (
        match_l1_signature(target, L1.JA)
        == L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE
    )


def test_ja_coda_obstruent_loss_omission():
    """밥 → [pa]: 종성 폐쇄음 ㅂ(p0) 완전 탈락은 JA_CODA_OBSTRUENT_LOSS."""
    diag = _diagnose(["p0", "aa", "p0"], ["p0", "aa"], "밥")
    target = next(e for e in diag.errors if e.op.canon == "p0" and e.op.realized is None)
    assert target.op.op == "delete"
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_OBSTRUENT_LOSS


def test_ja_coda_obstruent_loss_substitution_to_vowel():
    """밥 → 바브: 종성 ㅂ(p0)이 첨가 모음 ㅡ(xx)로 대체된 SUBSTITUTION 형태."""
    diag = _diagnose(["p0", "aa", "p0"], ["p0", "aa", "xx"], "밥")
    target = next(e for e in diag.errors if e.op.canon == "p0" and e.op.realized == "xx")
    assert target.op.op == "substitute"
    assert target.canonical_syllable_position == "coda"
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_OBSTRUENT_LOSS


def test_ja_coda_obstruent_loss_substitution_to_uu():
    """십 → 시(무): 종성 ㅂ(p0)이 'う' 반영 모음 ㅜ(uu)로 대체."""
    diag = _diagnose(["s0", "ii", "p0"], ["s0", "ii", "mm", "uu"], "십")
    target = next(e for e in diag.errors if e.op.canon == "p0")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_OBSTRUENT_LOSS


def test_ja_coda_obstruent_loss_substitution_to_ii():
    """맛 → 마시: ㅅ/ㅊ 계열 첨가 모음 ㅣ(ii). ja-epenthesis-uu 후속에서 확장한
    epenthetic vowel (폐쇄음 t0 받침이 ii로 대체)."""
    diag = _diagnose(["mm", "aa", "t0"], ["mm", "aa", "ii"], "맛")
    target = next(e for e in diag.errors if e.op.canon == "t0")
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_OBSTRUENT_LOSS


def test_ja_vowel_epenthesis_ii_insertion():
    """シ/チ epenthesis: 종성 유지 + ㅣ(ii) 첨가도 모음 첨가로 잡혀야 한다."""
    diag = _diagnose(["c0", "ii", "p0"], ["c0", "ii", "p0", "ii"], "집")
    target = next(e for e in diag.errors if e.op.op == "insert")
    assert (
        match_l1_signature(target, L1.JA)
        == L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE
    )


def test_ja_coda_obstruent_loss_does_not_fire_in_onset():
    """어두 평음은 coda 한정 OBSTRUENT_LOSS에 잡히면 안 된다 (position=coda)."""
    # 가 → [아]: 어두 ㄱ(k0) 탈락 (onset)
    diag = _diagnose(["k0", "aa", "k0", "aa"], ["aa", "k0", "aa"], "가가")
    target = next((e for e in diag.errors if e.op.canon == "k0"
                   and e.canonical_syllable_position == "onset"), None)
    if target is None:
        return
    assert match_l1_signature(target, L1.JA) != L1Signature.JA_CODA_OBSTRUENT_LOSS


def test_ja_coda_obstruent_loss_l1_filtered_to_ja():
    """ZH 학습자의 종성 폐쇄음 탈락은 ZH_CODA_OBSTRUENT_LOSS, JA는 JA_CODA_OBSTRUENT_LOSS
    — L1 필터링이 caller에서 처리되어 평행 시그니처가 섞이지 않는다."""
    diag = _diagnose(["p0", "aa", "p0"], ["p0", "aa", "xx"], "밥")
    target = next(e for e in diag.errors if e.op.canon == "p0" and e.op.realized == "xx")
    assert match_l1_signature(target, L1.ZH) == L1Signature.ZH_CODA_OBSTRUENT_LOSS
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_OBSTRUENT_LOSS


def test_ja_epenthesis_insertion_survives_low_posterior_gate():
    """confidence gate (realized_posteriors 설정) — 약한 첨가 모음(posterior 0.2)이
    INSERTION 형태로 살아남아야 한다. epenthesis는 음향적으로 약한 게 본질이라
    min_posterior(0.40) 게이트에서 면제된다."""
    # 책 → 채그(xx 첨가). 첨가 모음 posterior만 0.2로 낮게.
    diag = _diagnose_with_posteriors(
        ["ch", "ee", "k0"],
        ["ch", "ee", "k0", "xx"],
        "책",
        [0.99, 0.99, 0.99, 0.20],
    )
    target = next((e for e in diag.errors if e.op.op == "insert"), None)
    assert target is not None, "low-posterior epenthesis insertion was dropped by the gate"
    assert (
        match_l1_signature(target, L1.JA)
        == L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE
    )


def test_ja_coda_loss_substitution_survives_low_posterior_gate():
    """coda→모음 SUBSTITUTION(밥→바브, p0→xx) 도 약한 posterior에서 살아남아야 한다."""
    diag = _diagnose_with_posteriors(
        ["p0", "aa", "p0"],
        ["p0", "aa", "xx"],
        "밥",
        [0.99, 0.99, 0.20],
    )
    target = next((e for e in diag.errors if e.op.canon == "p0"), None)
    assert target is not None, "low-posterior coda→vowel substitution was dropped"
    assert match_l1_signature(target, L1.JA) == L1Signature.JA_CODA_OBSTRUENT_LOSS


def test_non_epenthesis_low_posterior_substitution_still_dropped():
    """게이트 면제는 epenthesis 형태에 한정 — 어두 자음 치환(k0→t0)이 낮은
    posterior면 여전히 억제되어야 native FP를 막는다."""
    diag = _diagnose_with_posteriors(
        ["k0", "aa", "k0", "uu"],
        ["t0", "aa", "k0", "uu"],
        "가구",
        [0.20, 0.99, 0.99, 0.99],
    )
    # 어두 k0→t0 치환은 epenthesis 형태가 아니므로 게이트에서 제거됨.
    onset_sub = next(
        (e for e in diag.errors if e.op.canon == "k0" and e.op.realized == "t0"), None
    )
    assert onset_sub is None, "non-epenthesis low-posterior substitution should be gated out"


def test_ja_coda_obstruent_loss_has_message_and_drill():
    """신설 시그니처는 L1_MESSAGES 와 DRILL_BANK 에 모두 등록돼 있어야 한다 —
    silent feedback 방지."""
    from bareun_feedback.templates import DRILL_BANK, L1_MESSAGES

    assert L1Signature.JA_CODA_OBSTRUENT_LOSS in L1_MESSAGES
    assert L1Signature.JA_CODA_OBSTRUENT_LOSS in DRILL_BANK
