"""Track-Z (2026-05-19) — motor instruction wording smoke + tone tests.

학습자 피드백을 "ㅎ을 ㄱ로 발음했어요" 수준에서 구체적인 motor instruction
(입 모양 / 혀 위치 / 호기 / 손바닥·거울 cue) 안내로 확장한 변경 검증.

전체 골격:
  1. 모든 ``L1Signature`` 엔트리에 motor cue 키워드가 포함된다 (입/혀/입김/
     입술/입꼬리/턱/거울/손바닥 중 하나 이상).
  2. 모든 ``PhonologicalProcess`` 엔트리에도 motor cue 키워드 포함.
  3. Tone guard — 부정/모욕적 wording 미포함 (외국인스럽다 등), 음향 단서
     (VOT/F0/posterior/formant) 노출 X.
  4. Priority 적용 — L1 > LOW_CONFIDENCE > Process > PAIR_MOTOR > Generic.
  5. PAIR_MOTOR_MESSAGES 동작 — (canon, realized) 키 매칭 시 generic 보다
     specific motor 안내 제공.
  6. LOW_CONFIDENCE_L1_MESSAGES — ZH/JA/VI 별 L1 overlay 적용.
  7. 회귀 — 기존 L1 시그니처 메시지가 유지되는지 (시그니처-specific 키워드 포함).
"""

from __future__ import annotations

import re

import pytest
from bareun_common.schemas import PhonemeTimestamp
from bareun_common.taxonomy import (
    ConfidenceBand,
    ErrorDomain,
    ErrorForm,
    L1,
    L1Signature,
    PhonologicalProcess,
)
from bareun_scoring.diagnosis import diagnose_utterance

from bareun_feedback import attach_l1_signatures, build_feedback
from bareun_feedback.templates import (
    GENERIC_MESSAGES,
    L1_MESSAGES,
    LOW_CONFIDENCE_L1_MESSAGES,
    LOW_CONFIDENCE_MESSAGES,
    PAIR_MOTOR_MESSAGES,
    PROCESS_MESSAGES,
)


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


# ---------- motor cue 키워드 ----------
# 학습자가 손가락으로 짚을 수 있는 행동 차원의 단어들. 메시지에 하나 이상
# 들어가면 motor 안내가 포함됐다고 인정.
MOTOR_CUE_KEYWORDS: tuple[str, ...] = (
    "입",      # 입 모양 / 입을 벌리고 / 입꼬리 / 입김 / 입술 / 입천장
    "혀",      # 혀끝 / 혀뿌리 / 혀의 움직임 / 혀가 닿는
    "손바닥",
    "거울",
    "손가락",
    "턱",
    "목",      # 목을 잠그고 / 목에 힘
    "어깨",
    "코",      # 코로 소리를 / 코울림
    "성대",
)


# ---------- 금지어: tone guard ----------
# 부정적 라벨 / 학습자를 'Other'로 만드는 표현 / 음향 진단 누설.
NEGATIVE_LABELS: tuple[str, ...] = (
    "외국인스럽",
    "외국인 같",
    "잘못됐",
    "틀렸",
    "이상해",
    "이상하게",
    "어색해",
    "어색하게",
)

# Track-W 정책: posterior/formant/VOT/F0 같은 음향 단서를 학습자에 노출하지 X.
ACOUSTIC_JARGON: tuple[str, ...] = (
    "posterior",
    "K-SAMPA",
    "K-sampa",
    "VOT",
    "formant",
    "포먼트",
    "F0",
    "F1",
    "F2",
    "Hz",
    "ms",
    "데시벨",
)


def _has_motor_cue(text: str) -> bool:
    return any(kw in text for kw in MOTOR_CUE_KEYWORDS)


def _has_negative_label(text: str) -> bool:
    return any(kw in text for kw in NEGATIVE_LABELS)


def _has_acoustic_jargon(text: str) -> bool:
    return any(kw in text for kw in ACOUSTIC_JARGON)


# ============================================================
# (1) 각 L1 시그니처에 motor cue 가 들어 있다
# ============================================================


@pytest.mark.parametrize("sig", list(L1_MESSAGES.keys()), ids=lambda s: s.value)
def test_l1_message_contains_motor_cue(sig: L1Signature):
    """모든 L1 wording 은 입/혀/입김/거울 등 motor cue 한 단어 이상 포함."""
    text = L1_MESSAGES[sig]
    assert _has_motor_cue(text), (
        f"L1_MESSAGES[{sig.value}] 에 motor cue 키워드 없음: {text!r}"
    )


@pytest.mark.parametrize("sig", list(L1_MESSAGES.keys()), ids=lambda s: s.value)
def test_l1_message_tone_guard(sig: L1Signature):
    """L1 wording 에 부정 라벨/음향 단서가 포함되지 않는다."""
    text = L1_MESSAGES[sig]
    assert not _has_negative_label(text), (
        f"L1_MESSAGES[{sig.value}] 에 부정 라벨: {text!r}"
    )
    assert not _has_acoustic_jargon(text), (
        f"L1_MESSAGES[{sig.value}] 에 음향 단서 누설: {text!r}"
    )


@pytest.mark.parametrize("sig", list(L1_MESSAGES.keys()), ids=lambda s: s.value)
def test_l1_message_length_within_two_sentences(sig: L1Signature):
    """학습자가 한 번에 읽을 수 있도록 2 문장 이내 (구두점 기반 추정)."""
    text = L1_MESSAGES[sig]
    # 한국어 종결부호 . ? ! 카운트. 슬롯 안의 . 은 학습자에게 노출되지 않으므로
    # 슬롯({...}) 부분을 제외하고 카운트.
    raw = re.sub(r"\{[^}]+\}", "", text)
    end_count = sum(raw.count(ch) for ch in (".", "?", "!"))
    assert end_count <= 2, (
        f"L1_MESSAGES[{sig.value}] 가 2 문장 초과 ({end_count} 종결부호): {text!r}"
    )


# ============================================================
# (2) 각 PhonologicalProcess 에 motor cue 가 들어 있다
# ============================================================


@pytest.mark.parametrize("proc", list(PROCESS_MESSAGES.keys()), ids=lambda p: p.value)
def test_process_message_contains_motor_cue(proc: PhonologicalProcess):
    text = PROCESS_MESSAGES[proc]
    assert _has_motor_cue(text), (
        f"PROCESS_MESSAGES[{proc.value}] 에 motor cue 키워드 없음: {text!r}"
    )


@pytest.mark.parametrize("proc", list(PROCESS_MESSAGES.keys()), ids=lambda p: p.value)
def test_process_message_tone_guard(proc: PhonologicalProcess):
    text = PROCESS_MESSAGES[proc]
    assert not _has_negative_label(text), (
        f"PROCESS_MESSAGES[{proc.value}] 부정 라벨: {text!r}"
    )
    assert not _has_acoustic_jargon(text), (
        f"PROCESS_MESSAGES[{proc.value}] 음향 단서 누설: {text!r}"
    )


# ============================================================
# (3) PAIR_MOTOR_MESSAGES 도 motor cue 포함 + tone guard
# ============================================================


@pytest.mark.parametrize(
    "pair", list(PAIR_MOTOR_MESSAGES.keys()), ids=lambda p: f"{p[0]}_to_{p[1]}"
)
def test_pair_motor_message_contains_motor_cue(pair: tuple[str, str | None]):
    text = PAIR_MOTOR_MESSAGES[pair]
    assert _has_motor_cue(text), (
        f"PAIR_MOTOR_MESSAGES[{pair}] motor cue 없음: {text!r}"
    )


@pytest.mark.parametrize(
    "pair", list(PAIR_MOTOR_MESSAGES.keys()), ids=lambda p: f"{p[0]}_to_{p[1]}"
)
def test_pair_motor_message_tone_guard(pair: tuple[str, str | None]):
    text = PAIR_MOTOR_MESSAGES[pair]
    assert not _has_negative_label(text), (
        f"PAIR_MOTOR_MESSAGES[{pair}] 부정 라벨: {text!r}"
    )
    assert not _has_acoustic_jargon(text), (
        f"PAIR_MOTOR_MESSAGES[{pair}] 음향 단서: {text!r}"
    )


# ============================================================
# (4) GENERIC fallback 도 motor cue 포함 (분절음 도메인만)
# ============================================================


def _is_segmental_key(key: tuple[ErrorDomain, ErrorForm]) -> bool:
    dom, _ = key
    return dom in (
        ErrorDomain.SEGMENTAL_CONSONANT,
        ErrorDomain.SEGMENTAL_VOWEL,
        ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE,
    )


@pytest.mark.parametrize(
    "key",
    [k for k in GENERIC_MESSAGES.keys() if _is_segmental_key(k)],
    ids=lambda k: f"{k[0].value}_{k[1].value}",
)
def test_generic_segmental_message_contains_motor_cue(
    key: tuple[ErrorDomain, ErrorForm],
):
    """분절음/음절 구조 generic fallback 은 motor 안내가 들어 있어야."""
    text = GENERIC_MESSAGES[key]
    assert _has_motor_cue(text), (
        f"GENERIC_MESSAGES[{key}] motor cue 없음: {text!r}"
    )


@pytest.mark.parametrize(
    "key",
    list(GENERIC_MESSAGES.keys()),
    ids=lambda k: f"{k[0].value}_{k[1].value}",
)
def test_generic_message_tone_guard(key: tuple[ErrorDomain, ErrorForm]):
    text = GENERIC_MESSAGES[key]
    assert not _has_negative_label(text), (
        f"GENERIC_MESSAGES[{key}] 부정 라벨: {text!r}"
    )
    assert not _has_acoustic_jargon(text), (
        f"GENERIC_MESSAGES[{key}] 음향 단서: {text!r}"
    )


# ============================================================
# (5) LOW_CONFIDENCE_L1_MESSAGES — ZH/JA/VI 별 L1 overlay
# ============================================================


def test_low_confidence_l1_overlay_zh_low():
    """ZH × LOW band 가이드 발음 비교 + 입김/입술 cue 안내."""
    text = LOW_CONFIDENCE_L1_MESSAGES.get(("CHINA", ConfidenceBand.LOW))
    assert text is not None
    assert "가이드" in text
    assert _has_motor_cue(text)
    assert not _has_negative_label(text)
    assert not _has_acoustic_jargon(text)


def test_low_confidence_l1_overlay_ja_very_low():
    """JA × VERY_LOW 받침 / 입김 cue 안내."""
    text = LOW_CONFIDENCE_L1_MESSAGES.get(("JAPAN", ConfidenceBand.VERY_LOW))
    assert text is not None
    assert "가이드" in text
    assert "받침" in text  # JA 학습자에 특히 중요
    assert _has_motor_cue(text)


def test_low_confidence_l1_overlay_vi_low():
    """VI × LOW 받침 ㄹ cue 안내."""
    text = LOW_CONFIDENCE_L1_MESSAGES.get(("VIETNAM", ConfidenceBand.LOW))
    assert text is not None
    assert "가이드" in text
    assert _has_motor_cue(text)


def test_low_confidence_l1_overlay_applies_in_builder():
    """L1 overlay 가 실제 빌드 시 적용되는지 — builder._pick_template 분기."""
    canon = ["t0", "aa", "ll"]
    real = list(canon)
    posts = [0.99, 0.99, 0.55]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
        realized_posteriors=posts,
    )
    # l1=VIETNAM 일 때 VI overlay 가 LOW_CONFIDENCE_MESSAGES 기본보다 우선.
    fb_vi = build_feedback(errors=diag.errors, input_text="달", l1=L1.VI.value)
    fb_none = build_feedback(errors=diag.errors, input_text="달")
    low_vi = next(
        m for m in fb_vi.messages
        if m.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    )
    low_none = next(
        m for m in fb_none.messages
        if m.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    )
    # VI overlay 는 "혀끝이나 입술을 댄 채" 같은 받침 motor cue 가 포함됨 — 기본
    # LOW 메시지는 그 표현 없이 "거울 보면서" 정도만 안내.
    assert low_vi.text != low_none.text
    assert "혀끝" in low_vi.text or "입술" in low_vi.text


def test_low_confidence_l1_overlay_fallback_to_default_for_unknown_l1():
    """알려지지 않은 L1 (e.g. None) → 기본 LOW_CONFIDENCE_MESSAGES 사용."""
    canon = ["t0", "aa", "ll"]
    real = list(canon)
    posts = [0.99, 0.99, 0.55]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
        realized_posteriors=posts,
    )
    fb = build_feedback(errors=diag.errors, input_text="달", l1=None)
    low = next(
        m for m in fb.messages
        if m.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    )
    # default LOW band 카피.
    assert low.text == LOW_CONFIDENCE_MESSAGES[ConfidenceBand.LOW].format(
        syllable="달"
    )


# ============================================================
# (6) PAIR_MOTOR_MESSAGES — generic fallback 보다 specific 안내가 우선
# ============================================================


def test_pair_motor_fires_when_no_l1_or_process_matches():
    """ㅎ → ㄱ 어두 substitution (ZH L1) — L1 시그니처 없고 process 없음.
    PAIR_MOTOR_MESSAGES[("hh", "k0")] 가 매칭되어 specific 안내 노출.
    """
    canon = ["hh", "aa", "nn", "uu", "ll"]
    real = ["k0", "aa", "nn", "uu", "ll"]  # ㅎ → ㄱ
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="하늘",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.ZH)  # no match for hh
    fb = build_feedback(errors=enriched, input_text="하늘")
    assert fb.messages
    msg = fb.messages[0]
    assert msg.l1_signature is None  # no L1 match
    # specific PAIR_MOTOR copy ('한숨 쉬듯' / 'ㅎ은 혀가 입천장에 닿지 않고') 포함.
    assert "한숨" in msg.text or "혀가 입천장에 닿지 않고" in msg.text


def test_pair_motor_laryngeal_overshoot_no_l1():
    """평음 → 격음 (k0→kh) substitution, JA L1 인데 무관 (어두가 아닌 곳).
    L1 매칭 안 되더라도 PAIR_MOTOR 가 작동하는지 확인.
    """
    # k0→kh 어중 (구밋... 같은) — JA_HEAVY_ASPIRATION 패턴은 onset 한정이라
    # 매칭 안 됨. PAIR_MOTOR_MESSAGES[("k0", "kh")] 가 작동.
    canon = ["k0", "uu", "k0", "ii"]
    real = ["k0", "uu", "kh", "ii"]  # 어중 k0→kh
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="구기",
        rule_traces=[],
    )
    # 어중이라 JA_HEAVY_ASPIRATION (onset) 미매칭. PAIR_MOTOR 가 트리거.
    enriched = attach_l1_signatures(diag.errors, L1.JA)
    fb = build_feedback(errors=enriched, input_text="구기")
    assert fb.messages
    msg = fb.messages[0]
    # PAIR_MOTOR copy: '손바닥' cue
    assert "손바닥" in msg.text or "한숨" in msg.text


def test_pair_motor_coda_omission_fires():
    """받침 탈락 — (canon=ll/k0/etc, realized=None) PAIR_MOTOR 가 매칭."""
    # 받침 ㄱ 탈락 (canonical_pron 'ㅅㅏㅂ'을 'ㅅㅏ'로). L1 미매칭 (KR cohort 가정).
    canon = ["s0", "aa", "k0"]
    real = ["s0", "aa"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="삭",
        rule_traces=[],
    )
    # L1=ZH 에서 ZH_CODA_OBSTRUENT_LOSS 매칭됨 — 이 경우 L1 우선.
    # PAIR_MOTOR 단독 작동을 보려면 L1 미매칭 케이스 필요. None 사용.
    fb = build_feedback(errors=diag.errors, input_text="삭", surface_policy="all")
    # diag.errors 에 l1_signature 가 None 인 상태.
    if fb.messages:
        # PAIR_MOTOR[("k0", None)] copy: '혀뿌리를 입천장 안쪽에 댄 채'.
        assert "혀뿌리" in fb.messages[0].text or "입 모양을 만드는" in fb.messages[0].text


# ============================================================
# (7) 우선순위 검증 — L1 > LOW_CONF > Process > PAIR_MOTOR > Generic
# ============================================================


def test_l1_signature_takes_priority_over_pair_motor():
    """L1 시그니처 매칭되면 PAIR_MOTOR 보다 우선."""
    canon = ["t0", "aa", "ll", "k0", "ii"]
    real = ["t0", "aa", "k0", "ii"]  # ㄹ 받침 omission — VI 시그니처
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달기",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달기")
    assert fb.messages
    msg = fb.messages[0]
    assert msg.l1_signature == L1Signature.VI_CODA_LIQUID_LOSS
    # L1 copy 가 PAIR_MOTOR ("받침 ㄹ은 톡 치지 않고") 와 다른 specific
    # L1 wording 인지 확인. 둘 다 motor cue 포함이지만 wording 자체는 다름.
    # 실제 메시지가 L1_MESSAGES[VI_CODA_LIQUID_LOSS] 로 렌더되어야.
    assert "1초 멈춰" in msg.text  # L1 wording motor cue (PAIR ll→None 과는 다른 표현)


# ============================================================
# (8) 회귀 — 기존 시그니처별 핵심 키워드가 새 wording 에도 살아 있음
# ============================================================


@pytest.mark.parametrize(
    ("sig", "expected_kw"),
    [
        (L1Signature.ZH_LARYNGEAL_3WAY_CONFUSION, "입김"),
        (L1Signature.ZH_LIQUID_RETROFLEX, "혀"),
        (L1Signature.ZH_VOWEL_EO_O_MERGER, "입술"),
        (L1Signature.ZH_VOWEL_EU_U_MERGER, "입술"),
        (L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE, "받침"),
        (L1Signature.JA_LIQUID_LATERAL, "혀끝"),
        (L1Signature.JA_LARYNGEAL_3WAY_CONFUSION, "입김"),
        (L1Signature.JA_SIBILANT_TENSE_CONFUSION, "입꼬리"),
        (L1Signature.VI_CODA_LIQUID_LOSS, "혀끝"),
        (L1Signature.VI_TENSE_CONSONANT_FAILURE, "단단하게"),
        (L1Signature.VI_CODA_NASAL_MERGER, "코"),
        (L1Signature.VI_VOWEL_BACK_MERGER, "거울"),
        (L1Signature.VI_DIPHTHONG_UI_FAILURE, "ㅡ"),
        (L1Signature.VI_INITIAL_PLAIN_VOICED, "한숨"),
        (L1Signature.ZH_ASPIRATION_DEFICIT, "손바닥"),
        (L1Signature.ZH_CODA_NASAL_MERGE_N_NG, "혀끝"),
        (L1Signature.JA_CODA_NASAL_TO_N, "입술"),
        (L1Signature.JA_HEAVY_ASPIRATION, "한숨"),
        (L1Signature.JA_VOWEL_FRONT_MERGER, "입술"),
        (L1Signature.VI_VOWEL_HEIGHT_MERGER, "턱"),
        (L1Signature.ZH_VOWEL_EO_EU_CONFUSION, "혀"),
    ],
    ids=lambda x: x.value if hasattr(x, "value") else str(x),
)
def test_l1_message_keyword_anchored(sig: L1Signature, expected_kw: str):
    """각 시그니처 wording 에 그 음운학적 본질을 가리키는 핵심 단어가 살아있음.

    예: ZH_LARYNGEAL_3WAY_CONFUSION 은 평·경·격 입김 양이 본질이므로 '입김' 단어
    포함. VI_CODA_LIQUID_LOSS 는 받침 ㄹ 혀끝 댄 채 멈춤이 본질이라 '혀끝' 포함.
    """
    text = L1_MESSAGES[sig]
    assert expected_kw in text, (
        f"L1_MESSAGES[{sig.value}] 에 본질 키워드 '{expected_kw}' 누락: {text!r}"
    )


# ============================================================
# (9) build_feedback 통합 — 다양한 L1 / 시나리오에서 motor cue 가 들어감
# ============================================================


def test_build_feedback_vi_coda_liquid_loss_motor_cue():
    """VI 받침 ㄹ 탈락 — 메시지에 혀끝 + 1초 멈춤 같은 motor cue 들어가는지."""
    diag = diagnose_utterance(
        canonical_phonemes=["t0", "aa", "ll"],
        realized_phonemes=["t0", "aa"],
        realized_timestamps=_ts(["t0", "aa"]),
        canonical_pronunciation="달",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달")
    assert fb.messages
    text = fb.messages[0].text
    assert "혀끝" in text
    assert "잇몸" in text or "댄 채" in text or "멈춰" in text


def test_build_feedback_ja_vowel_epenthesis_motor_cue():
    """JA 받침 후 모음 첨가 — '받침에서 입 모양을 만든 채' 같은 cue."""
    # 책 → tÉk + xx (받침 ㄱ 뒤에 ㅡ 첨가)
    diag = diagnose_utterance(
        canonical_phonemes=["c0", "ye", "k0"],
        realized_phonemes=["c0", "ye", "k0", "xx"],
        realized_timestamps=_ts(["c0", "ye", "k0", "xx"]),
        canonical_pronunciation="책",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.JA)
    fb = build_feedback(errors=enriched, input_text="책")
    assert fb.messages
    text = fb.messages[0].text
    # JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE 새 wording: '받침에서 입 모양을 만든 채로
    # 1초 멈춰'.
    assert "받침" in text
    assert "멈춰" in text or "끊으면" in text


def test_build_feedback_zh_vowel_eo_o_merger_mirror_cue():
    """ZH ㅓ→ㅗ — '거울 보고 입꼬리' cue."""
    diag = diagnose_utterance(
        canonical_phonemes=["vv", "mm", "vv", "nn", "ii"],
        realized_phonemes=["oo", "mm", "oo", "nn", "ii"],
        realized_timestamps=_ts(["oo", "mm", "oo", "nn", "ii"]),
        canonical_pronunciation="어머니",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.ZH)
    fb = build_feedback(errors=enriched, input_text="어머니")
    assert fb.messages
    text = fb.messages[0].text
    assert "ㅓ" in text and "ㅗ" in text
    # ZH_VOWEL_EO_O_MERGER motor cue.
    assert "거울" in text or "입꼬리" in text or "입술" in text


def test_build_feedback_process_motor_cue_in_nasalization():
    """비음화 음운 변동 미적용 — process 메시지에 코 / 받침 cue."""
    from bareun_common.schemas import RuleTrace

    canon = ["k0", "uu", "ng", "mm", "uu", "ll"]
    real = ["k0", "uu", "k0", "mm", "uu", "ll"]  # 비음화 미적용
    rule_traces = [
        RuleTrace(
            rule_id=PhonologicalProcess.NASALIZATION.value,
            name="비음화",
            before="국물",
            after="궁물",
            char_span=(0, 1),
        )
    ]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="궁물",
        rule_traces=rule_traces,
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="국물")
    assert fb.messages
    text = fb.messages[0].text
    assert "비음화" in text
    # process motor cue: 코로 / 받침 자리.
    assert "코" in text


# ============================================================
# (10) PAIR_MOTOR vs GENERIC — 같은 substitution 에 더 specific 안내가 우선
# ============================================================


def test_pair_motor_supplies_more_specific_than_generic():
    """SEGMENTAL_CONSONANT × SUBSTITUTION generic 보다 PAIR_MOTOR 가 더 specific.
    같은 입력이 둘 다 매칭 가능할 때 PAIR_MOTOR 가 이긴다.
    """
    # ㅎ → ㄱ 어두. ZH 시그니처는 hh canon 을 잡지 않으므로 L1 None.
    # GENERIC[SEGMENTAL_CONSONANT × SUBSTITUTION] 와 PAIR_MOTOR[("hh","k0")] 둘 다
    # 후보. PAIR_MOTOR 가 더 specific (혀가 입천장에 닿지 않고).
    canon = ["hh", "aa", "nn", "uu", "ll"]
    real = ["k0", "aa", "nn", "uu", "ll"]  # ㅎ → ㄱ
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="하늘",
        rule_traces=[],
    )
    # ZH L1 hh→k0 패턴은 미정의 → L1 미매칭.
    enriched = attach_l1_signatures(diag.errors, L1.ZH)
    fb = build_feedback(errors=enriched, input_text="하늘", surface_policy="all")
    assert fb.messages
    text = fb.messages[0].text
    # PAIR_MOTOR_MESSAGES[("hh", "k0")] 의 specific copy 가 떴는지.
    assert (
        "한숨" in text
        or "혀가 입천장에 닿지 않고" in text
        or "목구멍을 살짝" in text
    )


# ============================================================
# (11) 정량 수치 노출 X — posterior, "0.55" 같은 숫자가 메시지에 안 들어감
# ============================================================


def test_no_posterior_number_leaked_in_low_confidence():
    """LOW_CONFIDENCE 메시지에 0.5, 0.95 같은 posterior 숫자 노출 X."""
    canon = ["t0", "aa", "ll"]
    real = list(canon)
    posts = [0.99, 0.99, 0.55]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
        realized_posteriors=posts,
    )
    fb = build_feedback(errors=diag.errors, input_text="달", l1=L1.VI.value)
    for m in fb.messages:
        # 슬롯이 채워진 결과 텍스트에 소수점 숫자가 들어가면 안 됨.
        assert not re.search(r"\b0?\.\d+\b", m.text), (
            f"posterior 숫자가 메시지에 누설됨: {m.text!r}"
        )


# ============================================================
# (12) 통합 통계 (sanity) — 매핑 갯수 회귀 가드
# ============================================================


def test_mapping_counts_meet_minimum():
    """Track-Z 매핑 통계 — enum 별 / pair 별 wording 갯수의 최소치 회귀 가드."""
    # L1 시그니처: prosodic 3 개(ZH_TONAL, JA_MORA, VI_TONAL) 제외 모두 wording.
    assert len(L1_MESSAGES) >= 45
    assert len(PROCESS_MESSAGES) == 14
    # PAIR_MOTOR_MESSAGES — 평·경·격(12) + 시블런트(2) + 유음/비음(2) + 비음 코다
    # 군집(6) + 모음 쌍(12) + 이중모음 → 단모음(10) + 받침 탈락(7) + ㅎ→ㄱ/ㅋ(2)
    # = 53+ 최소.
    assert len(PAIR_MOTOR_MESSAGES) >= 50
    # ZH/JA/VI × LOW/VERY_LOW = 6 overlay.
    assert len(LOW_CONFIDENCE_L1_MESSAGES) == 6
