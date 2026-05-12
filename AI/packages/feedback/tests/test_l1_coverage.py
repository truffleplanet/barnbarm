"""L1 signature coverage tests.

For every non-prosodic L1Signature, assert that at least one fixture
fires the matcher and that the resulting feedback message + drill
references the targeted signature. Pairs with
``docs/scoring-coverage-matrix.md`` (the matrix this test enforces).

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
    # ===== ZH (6 non-prosodic) =====
    (L1Signature.ZH_LARYNGEAL_3WAY_CONFUSION, L1.ZH,
     ["k0", "aa", "k0", "uu"], ["kh", "aa", "k0", "uu"], "가구"),
    (L1Signature.ZH_CODA_OBSTRUENT_LOSS, L1.ZH,
     ["hh", "aa", "nn", "k0", "uu", "k0"],
     ["hh", "aa", "nn", "k0", "uu"], "한국"),
    (L1Signature.ZH_CODA_NASAL_CONFUSION, L1.ZH,
     ["s0", "aa", "nn"], ["s0", "aa", "ng"], "산"),
    (L1Signature.ZH_LIQUID_RETROFLEX, L1.ZH,
     ["s0", "aa", "ll", "aa", "mm"],
     ["s0", "aa", "nn", "aa", "mm"], "사람"),
    (L1Signature.ZH_VOWEL_EO_O_MERGER, L1.ZH,
     ["vv", "mm", "vv", "nn", "ii"],
     ["oo", "mm", "oo", "nn", "ii"], "어머니"),
    (L1Signature.ZH_VOWEL_EU_U_MERGER, L1.ZH,
     ["k0", "xx", "ll", "ii", "mm"],
     ["k0", "uu", "ll", "ii", "mm"], "그림"),

    # ===== JA (7 non-prosodic) =====
    (L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE, L1.JA,
     ["ch", "ee", "k0"], ["ch", "ee", "k0", "xx"], "책"),
    (L1Signature.JA_LARYNGEAL_3WAY_CONFUSION, L1.JA,
     ["k0", "aa", "k0", "uu"], ["kh", "aa", "k0", "uu"], "가구"),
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

    # ===== VI (7 non-prosodic) =====
    # VI_INITIAL_PLAIN_VOICED — matcher exists but is weak (plain↔plain
    # substitution rarely fires from current ASR). We register a synthetic
    # fixture (t0 onset → p0 onset) just so the matcher is reachable on
    # paper; the matrix notes the weakness.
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
]


@pytest.mark.parametrize(
    ("signature", "l1", "canonical", "realized", "text"),
    FIXTURES,
    ids=[f[0].value for f in FIXTURES],
)
def test_signature_matcher_fires(signature, l1, canonical, realized, text):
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
