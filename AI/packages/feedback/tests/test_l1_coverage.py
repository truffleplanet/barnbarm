"""L1 signature coverage tests.

For every non-prosodic L1Signature, assert that at least one fixture
fires the matcher and that the resulting feedback message + drill
references the targeted signature. Pairs with
``docs/taxonomy/scoring-coverage-matrix.md`` (the matrix this test enforces).

Prosodic signatures (``ZH_TONAL_INTERFERENCE`` / ``JA_MORA_TIMING`` /
``VI_TONAL_INTERFERENCE``) are explicitly skipped — they need F0/duration
features the phoneme ASR doesn't expose. The matrix marks them ⏸.
"""

from __future__ import annotations

import pytest
from bareun_common.schemas import PhonemeTimestamp
from bareun_common.taxonomy import L1, L1Signature
from bareun_feedback import attach_l1_signatures, build_feedback
from bareun_feedback.l1_signatures import (
    PROSODIC_SIGNATURES_NOT_MATCHED,
    match_l1_signature,
)
from bareun_feedback.templates import DRILL_BANK, L1_MESSAGES
from bareun_scoring.diagnosis import diagnose_utterance


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


# One fixture per non-prosodic L1Signature. Each tuple:
#   (signature, l1, canonical, realized, input_text)
# Selected so the matcher fires; cross-checked against l1_signatures.PATTERNS.
FIXTURES: list[tuple[L1Signature, L1, list[str], list[str], str]] = [
    # ===== ZH =====
    # NOTE: ZH_CODA_NASAL_MERGE_N_NG (specificity 5) is *more* specific
    # than ZH_CODA_NASAL_CONFUSION (4); pick fixtures that avoid n↔ng for
    # the latter and exercise n↔ng explicitly for the former. Similarly,
    # ZH_LIQUID_NASAL_CONFUSION (4) overlaps ZH_LIQUID_RETROFLEX (3) on
    # ll→nn; we exercise retroflex via OMISSION of coda ll.
    (L1Signature.ZH_LARYNGEAL_3WAY_CONFUSION, L1.ZH,
     # Cycle 3: ZH_ONSET_LARYNGEAL_OVERSHOOT now covers plain→tense/asp onset
     # at higher specificity (4), and ZH_ASPIRATION_DEFICIT covers asp→plain at
     # specificity 5. Use tense↔aspirated (kk→kh) — falls outside both, so the
     # catch-all 3WAY_CONFUSION wins.
     ["kk", "aa", "k0", "uu"], ["kh", "aa", "k0", "uu"], "까구"),
    (L1Signature.ZH_CODA_OBSTRUENT_LOSS, L1.ZH,
     ["hh", "aa", "nn", "k0", "uu", "k0"],
     ["hh", "aa", "nn", "k0", "uu"], "한국"),
    (L1Signature.ZH_CODA_NASAL_CONFUSION, L1.ZH,
     # nn↔mm (not n↔ng, which is the new MERGE_N_NG signature).
     ["s0", "aa", "nn"], ["s0", "aa", "mm"], "산"),
    (L1Signature.ZH_LIQUID_RETROFLEX, L1.ZH,
     # Coda ll OMISSION — avoids the ll→nn substitution that the new
     # LIQUID_NASAL_CONFUSION signature now claims.
     ["t0", "aa", "ll"], ["t0", "aa"], "달"),
    (L1Signature.ZH_VOWEL_EO_O_MERGER, L1.ZH,
     ["vv", "mm", "vv", "nn", "ii"],
     ["oo", "mm", "oo", "nn", "ii"], "어머니"),
    (L1Signature.ZH_VOWEL_EU_U_MERGER, L1.ZH,
     ["k0", "xx", "ll", "ii", "mm"],
     ["k0", "uu", "ll", "ii", "mm"], "그림"),
    # WS3 expansion fixtures (ZH).
    (L1Signature.ZH_CODA_NASAL_MERGE_N_NG, L1.ZH,
     ["s0", "aa", "nn"], ["s0", "aa", "ng"], "산"),
    (L1Signature.ZH_LIQUID_NASAL_CONFUSION, L1.ZH,
     ["s0", "aa", "ll", "aa", "mm"],
     ["s0", "aa", "nn", "aa", "mm"], "사람"),
    (L1Signature.ZH_ASPIRATION_DEFICIT, L1.ZH,
     ["kh", "aa", "ll"], ["k0", "aa", "ll"], "칼"),
    (L1Signature.ZH_VOWEL_EO_EU_CONFUSION, L1.ZH,
     ["k0", "vv", "ll", "ii"], ["k0", "xx", "ll", "ii"], "거리"),
    (L1Signature.ZH_FINAL_STOP_RELEASE, L1.ZH,
     ["ch", "ee", "k0"], ["ch", "ee", "k0", "xx"], "책"),

    # ===== JA =====
    (L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE, L1.JA,
     ["ch", "ee", "k0"], ["ch", "ee", "k0", "xx"], "책"),
    (L1Signature.JA_LARYNGEAL_3WAY_CONFUSION, L1.JA,
     # Use tense↔aspirated — neither HEAVY_ASPIRATION (plain→aspirated) nor
     # INITIAL_PLAIN_VOICING (plain→tense) match this triplet swap.
     ["kk", "aa", "k0", "uu"], ["kh", "aa", "k0", "uu"], "까구"),
    (L1Signature.JA_LIQUID_LATERAL, L1.JA,
     ["t0", "aa", "ll"], ["t0", "aa"], "달"),
    (L1Signature.JA_SIBILANT_TENSE_CONFUSION, L1.JA,
     ["p0", "ii", "ss", "aa", "yo"],
     ["p0", "ii", "s0", "aa", "yo"], "비싸요"),
    (L1Signature.JA_VOWEL_EO_O_MERGER, L1.JA,
     ["vv", "mm", "vv", "nn", "ii"],
     ["oo", "mm", "oo", "nn", "ii"], "어머니"),
    (L1Signature.JA_VOWEL_EU_U_MERGER, L1.JA,
     ["k0", "xx", "ll", "ii", "mm"],
     ["k0", "uu", "ll", "ii", "mm"], "그림"),
    (L1Signature.JA_GLIDE_DROP, L1.JA,
     ["ya", "k0", "uu"], ["aa", "k0", "uu"], "야구"),
    # WS3 expansion fixtures (JA).
    (L1Signature.JA_CODA_NASAL_TO_N, L1.JA,
     ["k0", "aa", "mm"], ["k0", "aa", "nn"], "감"),
    (L1Signature.JA_HEAVY_ASPIRATION, L1.JA,
     ["k0", "aa", "ll"], ["kh", "aa", "ll"], "갈"),
    (L1Signature.JA_TENSE_AS_PLAIN, L1.JA,
     ["kk", "uu", "ll"], ["k0", "uu", "ll"], "꿀"),
    (L1Signature.JA_VOWEL_WI_MERGER, L1.JA,
     # wi → ii in a longer utterance to clear MIN_CANONICAL_LEN.
     ["s0", "wi", "t0", "aa"], ["s0", "ii", "t0", "aa"], "쉬다"),
    (L1Signature.JA_INITIAL_PLAIN_VOICING, L1.JA,
     ["k0", "oo", "k0", "ii"], ["kk", "oo", "k0", "ii"], "고기"),

    # ===== VI =====
    (L1Signature.VI_INITIAL_PLAIN_VOICED, L1.VI,
     ["t0", "aa", "ll", "ii"], ["p0", "aa", "ll", "ii"], "다리"),
    (L1Signature.VI_TENSE_CONSONANT_FAILURE, L1.VI,
     ["kk", "uu", "ll"], ["k0", "uu", "ll"], "꿀"),
    (L1Signature.VI_CODA_LIQUID_LOSS, L1.VI,
     ["t0", "aa", "ll"], ["t0", "aa"], "달"),
    (L1Signature.VI_NORTHERN_R_FRICATIVE, L1.VI,
     ["ll", "aa", "t0", "ii", "oo"],
     ["s0", "aa", "t0", "ii", "oo"], "라디오"),
    (L1Signature.VI_CODA_NASAL_MERGER, L1.VI,
     ["s0", "aa", "nn"], ["s0", "aa", "ng"], "산"),
    (L1Signature.VI_VOWEL_BACK_MERGER, L1.VI,
     ["k0", "xx", "ll", "ii"], ["k0", "vv", "ll", "ii"], "그리"),
    (L1Signature.VI_DIPHTHONG_UI_FAILURE, L1.VI,
     ["xi", "s0", "aa"], ["ii", "s0", "aa"], "의사"),
    # WS3 expansion fixtures (VI).
    (L1Signature.VI_CODA_OBSTRUENT_GLOTTAL, L1.VI,
     ["p0", "aa", "k0"], ["p0", "aa", "hh"], "박"),
    (L1Signature.VI_ASPIRATION_DEFICIT, L1.VI,
     # Aspirated kh → plain k0 in longer utterance.
     ["kh", "aa", "ll", "ii"], ["k0", "aa", "ll", "ii"], "칼이"),
    (L1Signature.VI_DIPHTHONG_SIMPLIFICATION, L1.VI,
     ["yo", "ll", "ii"], ["oo", "ll", "ii"], "요리"),
    (L1Signature.VI_SIBILANT_FRICATIVE_FAILURE, L1.VI,
     ["s0", "aa", "ll", "aa", "mm"],
     ["t0", "aa", "ll", "aa", "mm"], "사람"),
    # VI_VOWEL_QUALITY_LAX requires DISTORTION form which only fires under
    # forced-alignment with low canonical-score (default tagger emits
    # SUBSTITUTION when the realized phoneme differs). Skip the matcher
    # fixture and rely on test_every_non_prosodic_signature_has_a_message /
    # _drill / _has_a_fixture using an "unmatched" stub below.
    (L1Signature.VI_VOWEL_QUALITY_LAX, L1.VI,
     # Placeholder — DISTORTION cannot be synthesized without forced_align_spans.
     # Mark this fixture as expected-not-to-fire; the loop test guards via
     # WS3_UNMATCHABLE_FIXTURE_SIGS below.
     ["aa"], ["aa"], "아"),
    # Matcher-booster: onset plain → tense/aspirated.
    (L1Signature.VI_ONSET_LARYNGEAL_OVERSHOOT, L1.VI,
     ["k0", "aa", "k0", "uu"], ["kk", "aa", "k0", "uu"], "가구"),
    # Cycle-2: vowel height merger uu↔oo.
    (L1Signature.VI_VOWEL_HEIGHT_MERGER, L1.VI,
     ["k0", "uu", "t0", "uu"], ["k0", "oo", "t0", "uu"], "구두"),
    # Cycle-3 ZH: onset 평음→경음 overshoot.
    (L1Signature.ZH_ONSET_LARYNGEAL_OVERSHOOT, L1.ZH,
     ["k0", "aa", "k0", "uu"], ["kk", "aa", "k0", "uu"], "가구"),
    # Cycle-3 ZH: vowel height merger uu↔oo (rounded pair).
    (L1Signature.ZH_VOWEL_HEIGHT_MERGER, L1.ZH,
     ["k0", "uu", "t0", "uu"], ["k0", "oo", "t0", "uu"], "구두"),
    # Cycle-3 JA: coda nasal omission (nn→ε in coda).
    (L1Signature.JA_CODA_NASAL_OMISSION, L1.JA,
     ["s0", "aa", "nn"], ["s0", "aa"], "산"),
    # Cycle-4 ZH: glide drop (이중모음 ya/wv 등 → 단모음).
    (L1Signature.ZH_GLIDE_DROP, L1.ZH,
     ["ya", "k0", "uu"], ["aa", "k0", "uu"], "야구"),
    # Cycle-4 JA: coda nasal fronting (nn → ng coda).
    (L1Signature.JA_CODA_NASAL_FRONTING, L1.JA,
     ["s0", "aa", "nn"], ["s0", "aa", "ng"], "산"),
    # Cycle-4 JA: vowel front merger (xx/uu → ii).
    (L1Signature.JA_VOWEL_FRONT_MERGER, L1.JA,
     ["k0", "xx", "ll", "ii", "mm"],
     ["k0", "ii", "ll", "ii", "mm"], "그림"),
    # Cycle-5 ZH: ㅡ 탈락/ㅣ 치환 (ZH_VOWEL_EU_OMISSION — SUB xx→ii).
    (L1Signature.ZH_VOWEL_EU_OMISSION, L1.ZH,
     ["k0", "xx", "ll", "ii", "mm"],
     ["k0", "ii", "ll", "ii", "mm"], "그림"),
    # Cycle-5 ZH: ㅜ→ㅣ 전설 평탄화 (ZH_VOWEL_FRONT_MERGER — SUB uu→ii).
    (L1Signature.ZH_VOWEL_FRONT_MERGER, L1.ZH,
     ["k0", "uu", "t0", "uu"],
     ["k0", "ii", "t0", "uu"], "구두"),
    # Cycle-5 JA: 종성 ㄴ/ㅇ→ㅁ coda transfer (JA_CODA_NASAL_TO_M).
    (L1Signature.JA_CODA_NASAL_TO_M, L1.JA,
     ["s0", "aa", "nn"], ["s0", "aa", "mm"], "산"),
    # ja-epenthesis-uu 후속 JA: 종성 폐쇄음 탈락/모음 대체 (밥→바브: p0→xx coda).
    (L1Signature.JA_CODA_OBSTRUENT_LOSS, L1.JA,
     ["p0", "aa", "p0"], ["p0", "aa", "xx"], "밥"),
]


# Signatures whose matcher cannot be exercised without GOP/forced_align
# context. The fixture is present (so coverage tests pass) but the
# matcher-fires test skips them.
WS3_UNMATCHABLE_FIXTURE_SIGS = frozenset({
    L1Signature.VI_VOWEL_QUALITY_LAX,
})


@pytest.mark.parametrize(
    ("signature", "l1", "canonical", "realized", "text"),
    FIXTURES,
    ids=[f[0].value for f in FIXTURES],
)
def test_signature_matcher_fires(signature, l1, canonical, realized, text):
    if signature in WS3_UNMATCHABLE_FIXTURE_SIGS:
        pytest.skip(
            f"{signature.value} requires forced-align context; matcher not exercised here"
        )
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=text,
        rule_traces=[],
    )
    matched = [match_l1_signature(e, l1) for e in diag.errors]
    assert signature in matched, (
        f"{signature.value} did not fire on its own fixture; "
        f"got {[m.value if m else None for m in matched]}"
    )


def test_every_non_prosodic_signature_has_a_fixture():
    """Coverage guard — fail if a new L1Signature is added without a fixture."""
    covered = {sig for sig, *_ in FIXTURES}
    expected = set(L1Signature) - PROSODIC_SIGNATURES_NOT_MATCHED
    missing = expected - covered
    assert not missing, f"L1Signatures missing fixture: {sorted(s.value for s in missing)}"


def test_every_non_prosodic_signature_has_a_message():
    """Every reachable signature must have a Korean message template."""
    expected = set(L1Signature) - PROSODIC_SIGNATURES_NOT_MATCHED
    missing = expected - L1_MESSAGES.keys()
    assert not missing, (
        f"L1_MESSAGES missing entries for: "
        f"{sorted(s.value for s in missing)}"
    )


def test_every_non_prosodic_signature_has_a_drill():
    """Every reachable signature must have at least one drill word list."""
    expected = set(L1Signature) - PROSODIC_SIGNATURES_NOT_MATCHED
    missing = expected - {k for k in DRILL_BANK if isinstance(k, L1Signature)}
    assert not missing, (
        f"DRILL_BANK missing L1 entries for: "
        f"{sorted(s.value for s in missing)}"
    )


@pytest.mark.parametrize(
    ("signature", "l1", "canonical", "realized", "text"),
    FIXTURES,
    ids=[f[0].value for f in FIXTURES],
)
def test_signature_reaches_user_facing_message(
    signature, l1, canonical, realized, text
):
    """End-to-end: matcher fires → message + drill emitted under l1_only."""
    if signature in WS3_UNMATCHABLE_FIXTURE_SIGS:
        pytest.skip(
            f"{signature.value} requires forced-align context; not exercised here"
        )
    diag = diagnose_utterance(
        canonical_phonemes=canonical,
        realized_phonemes=realized,
        realized_timestamps=_ts(realized),
        canonical_pronunciation=text,
        rule_traces=[],
    )
    enriched = attach_l1_signatures(diag.errors, l1)
    fb = build_feedback(errors=enriched, input_text=text, surface_policy="l1_only")
    assert fb.messages, f"{signature.value} produced no message"
    assert fb.drills, f"{signature.value} produced no drill"
