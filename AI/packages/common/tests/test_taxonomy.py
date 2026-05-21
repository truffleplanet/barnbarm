"""Verify taxonomy enums match docs/taxonomy/음운변화, 조음장애 유형 정의.md.

If a member is added/removed in the doc, this test pins the change to a
deliberate code edit instead of silent drift.
"""

from __future__ import annotations

from bareun_common.taxonomy import (
    L1,
    PHONOLOGICAL_PROCESS_TO_STANDARD_RULES,
    ConsonantSubdomain,
    ErrorDomain,
    ErrorForm,
    InsertionKind,
    L1Signature,
    OmissionPosition,
    PhonologicalProcess,
    ReadingPerformanceError,
    UtteranceType,
    VowelSubdomain,
)


def _names(enum_cls) -> set[str]:
    return {m.value for m in enum_cls}


def test_utterance_type_members():
    assert _names(UtteranceType) == {"VALID_ATTEMPT", "READING_PERFORMANCE"}


def test_reading_performance_error_members():
    assert _names(ReadingPerformanceError) == {
        "FILLER",
        "INSERTION_LEXICAL",
        "OMISSION_LEXICAL",
        "SUBSTITUTION_LEXICAL",
        "RESTART",
        "MUMBLING",
    }


def test_phonological_process_has_14_members():
    assert _names(PhonologicalProcess) == {
        "CODA_NEUTRALIZATION",
        "NASALIZATION",
        "LATERALIZATION",
        "PALATALIZATION",
        "ASPIRATION",
        "TENSIFICATION_OBSTRUENT",
        "TENSIFICATION_NASAL_STEM",
        "TENSIFICATION_SINOKOREAN_L",
        "TENSIFICATION_PROSPECTIVE_L",
        "TENSIFICATION_COMPOUND",
        "H_DELETION",
        "RESYLLABIFICATION",
        "CLUSTER_SIMPLIFICATION",
        "N_INSERTION",
    }


def test_error_form_members():
    assert _names(ErrorForm) == {"SUBSTITUTION", "OMISSION", "INSERTION", "DISTORTION"}


def test_error_domain_members():
    assert _names(ErrorDomain) == {
        "SEGMENTAL_CONSONANT",
        "SEGMENTAL_VOWEL",
        "SUPRASEGMENTAL_PROSODY",
        "SUPRASEGMENTAL_SYLLABLE_STRUCTURE",
        "PHONOLOGICAL_RULE_NONAPPLICATION",
        "PHONOLOGICAL_RULE_OVERAPPLICATION",
    }


def test_subtag_members():
    assert _names(OmissionPosition) == {
        "INITIAL_OMISSION",
        "MEDIAL_OMISSION",
        "CODA_OMISSION",
        "CLUSTER_OMISSION",
    }
    assert _names(InsertionKind) == {
        "VOWEL_EPENTHESIS",
        "GLIDE_INSERTION",
        "CONSONANT_INSERTION",
    }
    assert _names(ConsonantSubdomain) == {
        "LARYNGEAL_3WAY",
        "LIQUID_VARIANT",
        "CODA_RELEASE",
        "SIBILANT",
    }
    assert _names(VowelSubdomain) == {
        "MONOPHTHONG",
        "DIPHTHONG_GLIDE",
        "VOWEL_QUALITY",
    }


def test_l1_signature_counts_per_l1():
    # ZH: 7 original + 5 WS3 + 2 cycle-3 (ONSET_LARYNGEAL_OVERSHOOT,
    #     VOWEL_HEIGHT_MERGER) + 1 cycle-4 (GLIDE_DROP) + 2 cycle-5
    #     (VOWEL_EU_OMISSION, VOWEL_FRONT_MERGER) = 17
    # JA: 8 original + 5 WS3 + 1 cycle-3 (CODA_NASAL_OMISSION) + 2 cycle-4
    #     (CODA_NASAL_FRONTING, VOWEL_FRONT_MERGER) + 1 cycle-5
    #     (CODA_NASAL_TO_M) = 17
    # VI: 8 original + 5 WS3 + 1 VI_ONSET_LARYNGEAL_OVERSHOOT (matcher-booster)
    #     + 1 VI_VOWEL_HEIGHT_MERGER (cycle-2) = 15
    by_l1: dict[L1, int] = {L1.ZH: 0, L1.JA: 0, L1.VI: 0}
    for sig in L1Signature:
        by_l1[sig.l1] += 1
    assert by_l1 == {L1.ZH: 17, L1.JA: 17, L1.VI: 15}


def test_l1_signature_prefix_matches_l1_property():
    for sig in L1Signature:
        assert sig.value.startswith(f"{sig.l1.name}_")


def test_phonological_process_mapping_covers_all_members():
    assert set(PHONOLOGICAL_PROCESS_TO_STANDARD_RULES) == set(PhonologicalProcess)


def test_phonological_process_mapping_uses_known_standard_ids():
    from bareun_tts.taxonomy import STANDARD_RULE_IDS

    referenced = {
        rule_id for rules in PHONOLOGICAL_PROCESS_TO_STANDARD_RULES.values() for rule_id in rules
    }
    unknown = referenced - set(STANDARD_RULE_IDS)
    assert not unknown, f"unknown standard rule ids: {sorted(unknown)}"
