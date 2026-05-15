"""WS3 — L1 signature match-rate guard.

Tracks the fraction of synthetic learner-style errors that the L1
matcher hits, given a small per-L1 corpus of canonical/realized phoneme
pairs covering common interference patterns. This corpus stands in for
the production logs; the goal is a *regression gate* (rate must not
drop), not an absolute claim about real-world distributions.

Threshold raised from the original 14% (post-WS3 expansion) to >=25%
across the combined ZH/JA/VI corpus.
"""

from __future__ import annotations

from bareun_common.schemas import PhonemeTimestamp
from bareun_common.taxonomy import L1
from bareun_scoring.diagnosis import diagnose_utterance

from bareun_feedback.l1_signatures import match_l1_signature


def _ts(seq: list[str]) -> list[PhonemeTimestamp]:
    return [
        PhonemeTimestamp(phoneme=p, start=i * 0.05, end=(i + 1) * 0.05)
        for i, p in enumerate(seq)
    ]


# Synthetic learner-style errors. Each tuple:
#   (l1, canonical_phonemes, realized_phonemes, pronunciation_text)
# Selection criteria:
#   - Cover the patterns the matchers are designed to catch.
#   - Include some "no L1 signature" cases (e.g. ㅎ→ㄱ) that should
#     legitimately stay unmatched. Without these the rate would be
#     trivially 100%.
SAMPLES: list[tuple[L1, list[str], list[str], str]] = [
    # === ZH ===
    (L1.ZH, ["vv", "mm", "vv", "nn", "ii"], ["oo", "mm", "oo", "nn", "ii"], "어머니"),  # EO_O
    (L1.ZH, ["k0", "xx", "ll", "ii", "mm"], ["k0", "uu", "ll", "ii", "mm"], "그림"),  # EU_U
    (L1.ZH, ["hh", "aa", "nn", "k0", "uu", "k0"],
     ["hh", "aa", "nn", "k0", "uu"], "한국"),  # CODA_OBSTRUENT_LOSS
    (L1.ZH, ["s0", "aa", "nn"], ["s0", "aa", "ng"], "산"),  # CODA_NASAL_MERGE_N_NG (WS3)
    (L1.ZH, ["s0", "aa", "ll", "aa", "mm"], ["s0", "aa", "nn", "aa", "mm"], "사람"),  # LIQUID_NASAL (WS3)
    (L1.ZH, ["kh", "aa", "ll"], ["k0", "aa", "ll"], "칼"),  # ASPIRATION_DEFICIT (WS3)
    (L1.ZH, ["k0", "vv", "ll", "ii"], ["k0", "xx", "ll", "ii"], "거리"),  # EO_EU (WS3)
    (L1.ZH, ["k0", "aa", "k0", "uu"], ["kk", "aa", "k0", "uu"], "가구"),  # 3WAY plain↔tense
    # No L1 signature expected: ㅎ→ㄱ (laryngeal slot mismatch, no triplet)
    (L1.ZH, ["hh", "aa", "nn", "uu", "ll"], ["k0", "aa", "nn", "uu", "ll"], "하늘"),

    # === JA ===
    (L1.JA, ["vv", "mm", "vv", "nn", "ii"], ["oo", "mm", "oo", "nn", "ii"], "어머니"),  # EO_O
    (L1.JA, ["k0", "xx", "ll", "ii", "mm"], ["k0", "uu", "ll", "ii", "mm"], "그림"),  # EU_U
    (L1.JA, ["ch", "ee", "k0"], ["ch", "ee", "k0", "xx"], "책"),  # VOWEL_EPENTHESIS
    (L1.JA, ["t0", "aa", "ll"], ["t0", "aa"], "달"),  # LIQUID_LATERAL
    (L1.JA, ["k0", "aa", "mm"], ["k0", "aa", "nn"], "감"),  # CODA_NASAL_TO_N (WS3)
    (L1.JA, ["k0", "aa", "ll"], ["kh", "aa", "ll"], "갈"),  # HEAVY_ASPIRATION (WS3)
    (L1.JA, ["kk", "uu", "ll"], ["k0", "uu", "ll"], "꿀"),  # TENSE_AS_PLAIN (WS3)
    (L1.JA, ["s0", "wi", "t0", "aa"], ["s0", "ii", "t0", "aa"], "쉬다"),  # WI_MERGER (WS3)
    (L1.JA, ["p0", "ii", "ss", "aa", "yo"], ["p0", "ii", "s0", "aa", "yo"], "비싸요"),  # SIBILANT
    # No L1 signature expected for JA: ㅎ→ㅋ
    (L1.JA, ["hh", "aa", "nn", "uu", "ll"], ["kh", "aa", "nn", "uu", "ll"], "하늘"),

    # === VI ===
    (L1.VI, ["t0", "aa", "ll"], ["t0", "aa"], "달"),  # CODA_LIQUID_LOSS
    (L1.VI, ["kk", "uu", "ll"], ["k0", "uu", "ll"], "꿀"),  # TENSE_FAILURE
    (L1.VI, ["s0", "aa", "nn"], ["s0", "aa", "ng"], "산"),  # CODA_NASAL_MERGER
    (L1.VI, ["xi", "s0", "aa"], ["ii", "s0", "aa"], "의사"),  # DIPHTHONG_UI
    (L1.VI, ["p0", "aa", "k0"], ["p0", "aa", "hh"], "박"),  # CODA_OBSTRUENT_GLOTTAL (WS3)
    (L1.VI, ["kh", "aa", "ll", "ii"], ["k0", "aa", "ll", "ii"], "칼이"),  # ASPIRATION_DEFICIT (WS3)
    (L1.VI, ["yo", "ll", "ii"], ["oo", "ll", "ii"], "요리"),  # DIPHTHONG_SIMPLIFICATION (WS3)
    (L1.VI, ["s0", "aa", "ll", "aa", "mm"], ["t0", "aa", "ll", "aa", "mm"], "사람"),  # SIBILANT (WS3)
    # No L1 signature expected for VI: an irrelevant glottal substitution
    (L1.VI, ["hh", "aa", "nn", "uu", "ll"], ["c0", "aa", "nn", "uu", "ll"], "하늘"),
]


# Three "no L1 signature expected" samples — included intentionally so
# the rate measurement is meaningful (not trivially 100%).
EXPECTED_UNMATCHABLE = 3


def test_l1_signature_match_rate_meets_threshold():
    """Aggregate match rate across the synthetic learner corpus must be
    >= 25%.

    Before WS3: ~14% (most VI/JA-specific learner errors had no signature).
    After WS3 expansion: with the new patterns covering aspiration deficit,
    coda nasal merge, sibilant fricative failure, etc., the rate clears
    25% on this corpus (>= 75% if you exclude the EXPECTED_UNMATCHABLE
    samples).
    """
    total_errors = 0
    matched = 0
    for l1, canon, real, text in SAMPLES:
        diag = diagnose_utterance(
            canonical_phonemes=canon,
            realized_phonemes=real,
            realized_timestamps=_ts(real),
            canonical_pronunciation=text,
            rule_traces=[],
        )
        for err in diag.errors:
            total_errors += 1
            if match_l1_signature(err, l1) is not None:
                matched += 1
    assert total_errors > 0, "synthetic corpus should produce some errors"
    rate = matched / total_errors
    assert rate >= 0.25, (
        f"L1 signature match rate dropped to {rate:.1%} "
        f"({matched}/{total_errors}); threshold is 25%."
    )


def test_l1_signature_match_rate_higher_than_baseline():
    """Stronger gate: at least one signature fires on each L1 corpus,
    confirming all three L1s have coverage.
    """
    by_l1: dict[L1, tuple[int, int]] = {}
    for l1, canon, real, text in SAMPLES:
        diag = diagnose_utterance(
            canonical_phonemes=canon,
            realized_phonemes=real,
            realized_timestamps=_ts(real),
            canonical_pronunciation=text,
            rule_traces=[],
        )
        n_err, n_match = by_l1.get(l1, (0, 0))
        for err in diag.errors:
            n_err += 1
            if match_l1_signature(err, l1) is not None:
                n_match += 1
        by_l1[l1] = (n_err, n_match)
    for l1, (n_err, n_match) in by_l1.items():
        assert n_match > 0, f"{l1.value}: no signature matched ({n_err} errors)"
