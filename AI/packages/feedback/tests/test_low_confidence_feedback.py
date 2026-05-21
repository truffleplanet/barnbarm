"""Track-W (2026-05-19) — foreignness signal feedback rendering tests.

Builder + template smoke tests: when ``diagnose_utterance`` emits a
LOW_CONFIDENCE_ARTICULATION error, ``build_feedback`` must:

  - render the Track-W learner-friendly copy (no jargon, no negative
    labels, every message points to a concrete action)
  - set severity = "info" (soft hint, not a categorical verdict)
  - emit a HighlightSpan with kind="low_confidence"
  - keep the message _after_ any categorical substitution/process feedback
    so the learner sees actionable items first
  - honour surface_policy="l1_only" / "l1_plus_process" by *not* surfacing
    the LOW_CONFIDENCE signal (those policies are debug-mode floors)

See AI/docs/eval/foreignness-signal-2026-05-19.md.
"""

from __future__ import annotations

from bareun_common.schemas import PhonemeTimestamp
from bareun_common.taxonomy import ConfidenceBand, ErrorDomain, L1, L1Signature
from bareun_scoring.diagnosis import diagnose_utterance

from bareun_feedback import attach_l1_signatures, build_feedback


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


def test_low_confidence_message_uses_learner_friendly_copy():
    """LOW band → 가이드 발음 들어보세요 톤. No internal jargon."""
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
    fb = build_feedback(errors=diag.errors, input_text="달")
    low_conf_msgs = [
        m
        for m in fb.messages
        if m.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    ]
    assert len(low_conf_msgs) == 1
    msg = low_conf_msgs[0]
    assert msg.severity == "info"
    assert msg.confidence_band == ConfidenceBand.LOW
    # Friendly wording: invites comparison, no negative labels, no jargon.
    assert "가이드" in msg.text
    assert "K-SAMPA" not in msg.text
    assert "외국" not in msg.text
    assert "외국인" not in msg.text
    # Reference the actual syllable so the learner knows where to focus.
    assert "달" in msg.text


def test_very_low_confidence_message_invites_retry():
    """VERY_LOW band → 표준 발음과 다르게 들렸어요 + 다시 발음 톤."""
    canon = ["t0", "aa", "ll"]
    real = list(canon)
    posts = [0.99, 0.99, 0.30]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
        realized_posteriors=posts,
    )
    fb = build_feedback(errors=diag.errors, input_text="달")
    low_conf_msgs = [
        m
        for m in fb.messages
        if m.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    ]
    assert len(low_conf_msgs) == 1
    msg = low_conf_msgs[0]
    assert msg.confidence_band == ConfidenceBand.VERY_LOW
    assert "외국" not in msg.text
    # VERY_LOW asks the learner to retry.
    assert "다시" in msg.text or "발음해" in msg.text


def test_low_confidence_highlight_uses_new_kind():
    """HighlightSpan.kind = 'low_confidence' so FE can render softly."""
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
    fb = build_feedback(errors=diag.errors, input_text="달")
    low_conf_hls = [h for h in fb.highlights if h.kind == "low_confidence"]
    assert len(low_conf_hls) == 1


def test_substitution_message_precedes_low_confidence_in_output():
    """Substitution feedback (actionable) must surface before the soft
    low-confidence hint so the learner's attention lands there first."""
    canon = ["t0", "aa", "ll", "k0", "ii"]
    real = ["p0", "aa", "ll", "k0", "ii"]  # t0→p0 substitution
    posts = [0.95, 0.99, 0.55, 0.99, 0.99]  # ll at LOW
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달기",
        rule_traces=[],
        realized_posteriors=posts,
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달기")
    assert len(fb.messages) >= 2
    # First message must be the substitution (categorical) feedback.
    assert fb.messages[0].error_domain != ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    # The low-confidence hint sits at the tail.
    assert (
        fb.messages[-1].error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    )


def test_l1_signature_takes_priority_over_low_confidence_wording():
    """If an L1 matcher *does* attach to a LOW_CONFIDENCE position (rare —
    most matchers require a specific ErrorForm), the L1 wording wins."""
    # We can't trigger L1 attach on a LOW_CONFIDENCE error through the
    # public match_l1_signature path (all PATTERNS require a specific
    # error_form). Instead, simulate by overriding the tag directly to
    # cover the _pick_template fallthrough.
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
    low_conf = [
        e
        for e in diag.errors
        if e.tags.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
    ]
    assert len(low_conf) == 1
    err = low_conf[0]
    # Force an L1 signature on the low-confidence error so the priority
    # branch is exercised.
    forced_tags = err.tags.model_copy(
        update={"l1_signature": L1Signature.VI_CODA_LIQUID_LOSS}
    )
    forced = type(err)(
        op=err.op,
        tags=forced_tags,
        canonical_syllable_index=err.canonical_syllable_index,
        canonical_syllable_position=err.canonical_syllable_position,
        asr_posterior=err.asr_posterior,
    )
    fb = build_feedback(errors=[forced], input_text="달")
    assert len(fb.messages) == 1
    # The L1 template fired (Track-Z motor wording uses 받침 + 혀끝 cue;
    # cf. FE phoneme-guides.ts tone).
    txt = fb.messages[0].text
    assert "받침" in txt or "종성" in txt
    # VI_CODA_LIQUID_LOSS motor cue marker — distinguishes from default
    # LOW_CONFIDENCE band copy which doesn't mention 혀끝.
    assert "혀끝" in txt


def test_low_confidence_hidden_under_l1_only_policy():
    """Conservative policy floors hide LOW_CONFIDENCE — it isn't an L1
    or process diagnosis, so the FP-defense modes drop it."""
    canon = ["t0", "aa", "ll"]
    real = list(canon)
    posts = [0.99, 0.99, 0.30]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
        realized_posteriors=posts,
    )
    fb_l1 = build_feedback(
        errors=diag.errors, input_text="달", surface_policy="l1_only"
    )
    fb_proc = build_feedback(
        errors=diag.errors, input_text="달", surface_policy="l1_plus_process"
    )
    assert fb_l1.messages == []
    assert fb_proc.messages == []


def test_low_confidence_default_policy_surfaces():
    """Default surface_policy='all' must surface the Track-W signal."""
    canon = ["t0", "aa", "ll"]
    real = list(canon)
    posts = [0.99, 0.99, 0.45]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달",
        rule_traces=[],
        realized_posteriors=posts,
    )
    fb = build_feedback(errors=diag.errors, input_text="달")
    assert any(
        m.error_domain == ErrorDomain.LOW_CONFIDENCE_ARTICULATION
        for m in fb.messages
    )


def test_low_confidence_no_drill_emitted():
    """LOW_CONFIDENCE positions don't produce a drill — there's no
    specific phoneme contrast to practise; the learner compares with the
    reference instead."""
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
    fb = build_feedback(errors=diag.errors, input_text="달")
    assert fb.drills == []
