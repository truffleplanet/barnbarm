"""False-positive control tests.

Each test simulates a scenario where ASR output diverges from canonical
but the divergence isn't a learner pronunciation error: ASR uncertainty,
suspiciously short utterance, large length deviation. The diagnoser must
either suppress the bad diagnosis or skip the whole utterance.
"""

from __future__ import annotations

from bareun_common.schemas import PhonemeTimestamp
from bareun_scoring.diagnosis import (
    DEFAULT_MIN_POSTERIOR,
    diagnose_utterance,
)


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


def test_low_posterior_substitution_suppressed():
    """학습자가 ㄱ을 정확히 발음했지만 ASR이 노이즈 때문에 ㅋ로 잘못 분류,
    posterior=0.25로 낮음. 진단 발화하면 false positive — 가드가 잡아야."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    posteriors = [0.25, 0.95, 0.95, 0.95, 0.95]  # ASR 자신 없음
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=posteriors,
    )
    assert diag.errors == []
    assert diag.events == []


def test_high_posterior_substitution_kept():
    """동일한 SUB이지만 posterior=0.92로 높으면 진단 발화."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    posteriors = [0.92, 0.95, 0.95, 0.95, 0.95]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=posteriors,
    )
    assert len(diag.errors) == 1
    assert diag.errors[0].asr_posterior == 0.92


def test_deletion_not_gated_by_posterior():
    """OMISSION은 realized phoneme이 없으니 posterior 가드 대상 아님.
    종성 탈락은 ASR 신뢰도와 별개로 판정."""
    canon = ["t0", "aa", "ll"]
    real = ["t0", "aa"]
    posteriors = [0.9, 0.9]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
        realized_posteriors=posteriors,
    )
    assert len(diag.errors) == 1
    assert diag.errors[0].op.op == "delete"


def test_short_canonical_skipped_with_reason():
    """1-2 음소 발화는 alignment edit op이 너무 노이지. 통째 skip."""
    diag = diagnose_utterance(
        canonical_phonemes=["k0", "aa"],
        realized_phonemes=["kh", "aa"],
        realized_timestamps=_ts(["kh", "aa"]),
        canonical_pronunciation="가",
        rule_traces=[],
    )
    assert diag.errors == []
    assert diag.events == []
    assert diag.skipped_reason is not None
    assert "too short" in diag.skipped_reason


def test_large_length_deviation_skipped():
    """canonical 6 vs realized 2 → 67% 차이. reading-performance 의심,
    per-phoneme 진단보다 'undefined' 응답이 안전. 학습자 모드 기본값
    (MAX_LEN_DEVIATION=1.0)에서는 통과되므로 명시 override로 가드 의도 검증."""
    canon = ["hh", "aa", "nn", "k0", "uu", "k0"]
    real = ["aa", "nn"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="한국",
        rule_traces=[],
        max_len_deviation=0.5,
    )
    assert diag.errors == []
    assert diag.skipped_reason is not None
    assert "length deviation" in diag.skipped_reason


def test_threshold_overridable_per_call():
    """캐릭터별 진단 정책 다를 수 있으니 임계값은 호출자가 끌 수 있어야."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    posteriors = [0.30, 0.95, 0.95, 0.95, 0.95]

    # default — 0.30 < DEFAULT_MIN_POSTERIOR이라 suppress.
    diag1 = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=posteriors,
    )
    assert diag1.errors == []

    # override 0.0 → 모든 posterior 통과.
    diag2 = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=posteriors,
        min_posterior=0.0,
    )
    assert len(diag2.errors) == 1


def test_no_posteriors_disables_confidence_gate():
    """posteriors=None이면 v1과 동일 동작 (legacy caller 호환)."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=None,
    )
    assert len(diag.errors) == 1
    assert diag.errors[0].asr_posterior is None


def test_posterior_attached_to_kept_error():
    """진단된 오류에 ASR posterior가 첨부되어 downstream에서 가중치로 쓸 수 있어야."""
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    posteriors = [0.85, 0.95, 0.95, 0.95, 0.95]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=posteriors,
    )
    assert diag.errors[0].asr_posterior == 0.85


def test_default_min_posterior_constant_is_in_learner_band():
    """The threshold should stay in the learner-calibrated band.

    WS1 relaxed the constant from the native FP-audit value (0.55) down to
    the WS6-aligned learner hypothesis (0.35). The acceptable band is
    0.25–0.45: below 0.25 we re-enable ASR-confusion FPs the gate exists
    to catch; above 0.45 we silently drop genuine L2 substitutions whose
    posterior is naturally lower than native-speaker tokens. The WS6
    sweep report may move the value within this band once empirical data
    is available; the test exists to catch accidental reversion."""
    assert 0.25 <= DEFAULT_MIN_POSTERIOR <= 0.45
