"""End-to-end builder tests: diagnosis → FeedbackResult."""

from __future__ import annotations

from bareun_common.schemas import PhonemeTimestamp
from bareun_common.taxonomy import L1, L1Signature, PhonologicalProcess
from bareun_scoring.diagnosis import diagnose_utterance

from bareun_feedback import attach_l1_signatures, build_feedback


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


def test_l1_signature_message_picks_targeted_template():
    diag = diagnose_utterance(
        canonical_phonemes=["t0", "aa", "ll", "k0", "ii"],
        realized_phonemes=["t0", "aa", "k0", "ii"],
        realized_timestamps=_ts(["t0", "aa", "k0", "ii"]),
        canonical_pronunciation="달기",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달기")
    assert len(fb.messages) == 1
    msg = fb.messages[0]
    # Should reference the targeted Vietnamese ㄹ feedback, not the generic.
    # Track-Z (2026-05-19): the learner-friendly motor wording uses "받침"
    # (cf. FE phoneme-guides.ts) instead of "종성"; either term qualifies as
    # signature-specific copy. "혀끝" / "혀끝을 댄 채" is the VI_CODA_LIQUID_LOSS
    # motor cue marker — generic OMISSION fallback wouldn't include it.
    assert "ㄹ" in msg.text
    assert "받침" in msg.text or "종성" in msg.text
    assert "혀끝" in msg.text  # VI_CODA_LIQUID_LOSS motor cue
    # OMISSION → warn (re-take prompted).
    assert msg.severity == "warn"


def test_highlight_indexes_input_text():
    diag = diagnose_utterance(
        canonical_phonemes=["t0", "aa", "ll", "k0", "ii"],
        realized_phonemes=["t0", "aa", "k0", "ii"],
        realized_timestamps=_ts(["t0", "aa", "k0", "ii"]),
        canonical_pronunciation="달기",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달기")
    assert len(fb.highlights) == 1
    hl = fb.highlights[0]
    # ㄹ omission landed on syllable 0 ("달") of input "달기".
    assert hl.char_start == 0
    assert hl.char_end == 1
    assert hl.kind == "missing"


def test_drill_returned_with_canonical_realized_pair():
    diag = diagnose_utterance(
        canonical_phonemes=["t0", "aa", "ll", "k0", "ii"],
        realized_phonemes=["t0", "aa", "k0", "ii"],
        realized_timestamps=_ts(["t0", "aa", "k0", "ii"]),
        canonical_pronunciation="달기",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달기")
    assert len(fb.drills) == 1
    drill = fb.drills[0]
    assert drill.canonical == "ㄹ"
    assert drill.realized == "(없음)"
    assert "달" in drill.example_words


def test_phonological_process_template_when_l1_misses():
    """Process-level template fires when no L1 signature matched."""
    # Plain process diagnosis (not a known L1 signature pattern).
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
    enriched = attach_l1_signatures(diag.errors, L1.VI)  # no VI sig fires here
    # Process-level template needs the broader policy — under the default
    # "l1_only" the process-only diagnosis would be hidden as the FP audit
    # designed.
    fb = build_feedback(
        errors=enriched, input_text="국물", surface_policy="l1_plus_process"
    )
    assert len(fb.messages) == 1
    assert "비음화" in fb.messages[0].text
    assert fb.highlights[0].kind == "rule_applied"


def test_generic_fallback_when_neither_l1_nor_process_matches():
    """ㅎ → ㅋ in onset is neither a known L1 sig (no triplet for hh) nor
    a phonological process — generic SEGMENTAL_CONSONANT/SUBSTITUTION fires.

    Generic-only diagnoses are hidden under both default policies; the
    "all" policy is for debugging / dev review.
    """
    canon = ["hh", "aa", "nn", "uu", "ll"]
    real = ["k0", "aa", "nn", "uu", "ll"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="하늘",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.ZH)  # no match
    fb = build_feedback(errors=enriched, input_text="하늘", surface_policy="all")
    assert len(fb.messages) == 1
    assert "ㅎ" in fb.messages[0].text
    assert "ㄱ" in fb.messages[0].text


def test_l1_only_policy_hides_process_and_generic():
    """Under the conservative l1_only policy, non-L1 diagnoses are not
    surfaced.

    This is the FP-defense floor — process- and generic-only errors get
    no message/highlight/drill. WS3's new default is l1_plus_process (the
    LLM augmentation path on the BE side absorbs the increased surfacing
    risk), so the conservative behavior is now opt-in via explicit policy.
    UI can still query the raw diagnosis if it wants to render them as
    "minor" hints.
    """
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
    fb_l1_only = build_feedback(
        errors=enriched, input_text="국물", surface_policy="l1_only"
    )
    assert fb_l1_only.messages == []
    assert fb_l1_only.highlights == []
    assert fb_l1_only.drills == []


def test_default_policy_is_all_and_surfaces_processes():
    """Track-C 2026-05-19 default policy = "all". PhonologicalProcess
    diagnoses surface without needing an explicit policy override.
    """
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
    fb_default = build_feedback(errors=enriched, input_text="국물")
    assert fb_default.messages, "default policy should surface process diagnoses"
    assert any("비음화" in m.text for m in fb_default.messages)


def test_default_policy_surfaces_generic_when_no_l1_or_process():
    """Track-C 2026-05-19: with default "all", L1-mismatched substitutions
    that have no PhonologicalProcess match still surface via the
    Domain × Form generic template.

    Previously (B-2 default "l1_only" / WS1 default "l1_plus_process")
    this case was hidden, suppressing the universal "wav2vec2 + g2pk2"
    error wording for the majority of diagnoses where the learner's L1
    happened not to match.  The default must surface a non-empty
    message + highlight + (when a PAIR_DRILL bank entry exists) drill.
    """
    canon = ["hh", "aa", "nn", "uu", "ll"]
    real = ["k0", "aa", "nn", "uu", "ll"]  # ㅎ → ㄱ — no ZH L1 sig for hh
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="하늘",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.ZH)
    fb_default = build_feedback(errors=enriched, input_text="하늘")
    assert fb_default.messages, (
        "default policy must surface universal Domain×Form wording when no "
        "L1 signature attaches"
    )
    # No L1 signature attached → l1_signature must be None and wording falls
    # back to generic. The message still names the contrast.
    msg = fb_default.messages[0]
    assert msg.l1_signature is None
    assert "ㅎ" in msg.text
    assert "ㄱ" in msg.text
    # Highlight should land on syllable 0 (the 하 → 가 swap).
    assert any(h.char_start == 0 for h in fb_default.highlights)


def test_drill_dedupe_within_utterance():
    """Same L1 signature firing twice → one drill, not two."""
    canon = ["t0", "aa", "ll", "mm", "uu", "ll"]  # 달물
    real = ["t0", "aa", "mm", "uu"]  # 두 번 ㄹ 탈락
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="달물",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달물")
    # Two errors → two messages + two highlights, but a single drill entry
    # for the dominant VI_CODA_LIQUID_LOSS pattern.
    assert len(fb.messages) >= 1
    assert len(fb.drills) == 1


def test_no_errors_returns_empty_feedback():
    diag = diagnose_utterance(
        canonical_phonemes=["k0", "uu", "ng", "mm", "uu", "ll"],
        realized_phonemes=["k0", "uu", "ng", "mm", "uu", "ll"],
        realized_timestamps=_ts(["k0", "uu", "ng", "mm", "uu", "ll"]),
        canonical_pronunciation="궁물",
        rule_traces=[],
    )
    fb = build_feedback(errors=diag.errors, input_text="국물")
    assert fb.messages == []
    assert fb.highlights == []
    assert fb.drills == []


def test_feedback_message_carries_diagnosis_context():
    """WS3: FeedbackMessage must carry the diagnosis context fields
    (error_form / error_domain / l1_signature / canonical / realized /
    posterior / syllable_index) so the downstream LLM augmentation path
    can read them without re-running diagnosis."""
    diag = diagnose_utterance(
        canonical_phonemes=["t0", "aa", "ll", "k0", "ii"],
        realized_phonemes=["t0", "aa", "k0", "ii"],
        realized_timestamps=_ts(["t0", "aa", "k0", "ii"]),
        canonical_pronunciation="달기",
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, L1.VI)
    fb = build_feedback(errors=enriched, input_text="달기")
    assert len(fb.messages) == 1
    msg = fb.messages[0]
    # Coda ㄹ omission for a VI learner → VI_CODA_LIQUID_LOSS.
    assert msg.l1_signature == L1Signature.VI_CODA_LIQUID_LOSS
    assert msg.error_form is not None  # OMISSION
    assert msg.canonical == "ll"
    assert msg.realized is None  # OMISSION has no realized phoneme
    assert msg.syllable_index == 0  # error landed on 달


def test_feedback_message_context_for_substitution():
    """SUBSTITUTION error carries both canonical and realized as K-SAMPA."""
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
    msg = fb.messages[0]
    assert msg.l1_signature == L1Signature.ZH_VOWEL_EO_O_MERGER
    assert msg.canonical == "vv"
    assert msg.realized == "oo"


def test_severity_high_confidence_substitution_is_warn():
    canon = ["k0", "uu", "ll", "mm", "ii"]
    real = ["kh", "uu", "ll", "mm", "ii"]
    diag = diagnose_utterance(
        canonical_phonemes=canon,
        realized_phonemes=real,
        realized_timestamps=_ts(real),
        canonical_pronunciation="굴미",
        rule_traces=[],
        realized_posteriors=[0.95, 0.95, 0.95, 0.95, 0.95],
    )
    enriched = attach_l1_signatures(diag.errors, L1.JA)
    fb = build_feedback(errors=enriched, input_text="굴미")
    assert len(fb.messages) == 1
    assert fb.messages[0].severity == "warn"
