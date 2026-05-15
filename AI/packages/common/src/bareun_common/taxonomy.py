"""Machine-readable mirror of docs/음운변화, 조음장애 유형 정의.md.

L2 Korean learner diagnosis taxonomy. Source of truth for the
`utterance_type / reading_performance / phonological_process / error_form /
error_domain / l1_signature` tag set used across AI ↔ BE ↔ FE.

Companion to `bareun_tts.taxonomy` (TTS-side standard rule IDs); the two
are linked via `PHONOLOGICAL_PROCESS_TO_STANDARD_RULES`.

Any change here requires the same change in the doc.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final

TAXONOMY_VERSION: Final[str] = "v0"


# ---------- Learner L1 ----------


class L1(StrEnum):
    """Learner's first language. Prefix of every `L1Signature` member.

    Values mirror BE's `NationalCode` enum names so the wire payload from
    api-gateway → ai-service → Kafka can be passed through without
    translation. Member identifiers (ZH/JA/VI) stay short for in-tree use.
    """

    ZH = "CHINA"      # Mandarin Chinese
    JA = "JAPAN"      # Japanese
    VI = "VIETNAM"    # Vietnamese


# ---------- Part 0. Reading performance vs. valid attempt ----------


class UtteranceType(StrEnum):
    """Top-level branch: is this a pronunciation-analyzable utterance at all?"""

    VALID_ATTEMPT = "VALID_ATTEMPT"
    READING_PERFORMANCE = "READING_PERFORMANCE"


class ReadingPerformanceError(StrEnum):
    """Reading-execution failures — diagnosed before pronunciation analysis,
    excluded from the accuracy score."""

    FILLER = "FILLER"
    INSERTION_LEXICAL = "INSERTION_LEXICAL"
    OMISSION_LEXICAL = "OMISSION_LEXICAL"
    SUBSTITUTION_LEXICAL = "SUBSTITUTION_LEXICAL"
    RESTART = "RESTART"
    MUMBLING = "MUMBLING"


# ---------- Part I. Korean phonological processes ----------


class PhonologicalProcess(StrEnum):
    """The 14 Korean phonological rules that create orthography↔surface
    mismatches. Used to label which rule was (non-)applied in learner output."""

    CODA_NEUTRALIZATION = "CODA_NEUTRALIZATION"
    NASALIZATION = "NASALIZATION"
    LATERALIZATION = "LATERALIZATION"
    PALATALIZATION = "PALATALIZATION"
    ASPIRATION = "ASPIRATION"
    TENSIFICATION_OBSTRUENT = "TENSIFICATION_OBSTRUENT"
    TENSIFICATION_NASAL_STEM = "TENSIFICATION_NASAL_STEM"
    TENSIFICATION_SINOKOREAN_L = "TENSIFICATION_SINOKOREAN_L"
    TENSIFICATION_PROSPECTIVE_L = "TENSIFICATION_PROSPECTIVE_L"
    TENSIFICATION_COMPOUND = "TENSIFICATION_COMPOUND"
    H_DELETION = "H_DELETION"
    RESYLLABIFICATION = "RESYLLABIFICATION"
    CLUSTER_SIMPLIFICATION = "CLUSTER_SIMPLIFICATION"
    N_INSERTION = "N_INSERTION"


PHONOLOGICAL_PROCESS_TO_STANDARD_RULES: Final[dict[PhonologicalProcess, tuple[str, ...]]] = {
    PhonologicalProcess.CODA_NEUTRALIZATION: ("표준-제9항",),
    PhonologicalProcess.NASALIZATION: ("표준-제18항", "표준-제19항"),
    PhonologicalProcess.LATERALIZATION: ("표준-제20항",),
    PhonologicalProcess.PALATALIZATION: ("표준-제17항",),
    PhonologicalProcess.ASPIRATION: ("표준-제12항-1",),
    PhonologicalProcess.TENSIFICATION_OBSTRUENT: ("표준-제23항",),
    PhonologicalProcess.TENSIFICATION_NASAL_STEM: ("표준-제24항", "표준-제25항"),
    PhonologicalProcess.TENSIFICATION_SINOKOREAN_L: ("표준-제26항",),
    PhonologicalProcess.TENSIFICATION_PROSPECTIVE_L: ("표준-제27항",),
    PhonologicalProcess.TENSIFICATION_COMPOUND: ("표준-제28항", "표준-제30항"),
    PhonologicalProcess.H_DELETION: ("표준-제12항-4",),
    PhonologicalProcess.RESYLLABIFICATION: ("표준-제13항", "표준-제14항"),
    PhonologicalProcess.CLUSTER_SIMPLIFICATION: ("표준-제10항", "표준-제11항"),
    PhonologicalProcess.N_INSERTION: ("표준-제29항",),
}


# ---------- Part II-A. Error form ----------


class ErrorForm(StrEnum):
    """Shape of the error in the phoneme-aligned diff (target SF vs realized SF)."""

    SUBSTITUTION = "SUBSTITUTION"
    OMISSION = "OMISSION"
    INSERTION = "INSERTION"
    DISTORTION = "DISTORTION"


class OmissionPosition(StrEnum):
    """Sub-tag for `OMISSION` — position within the syllable."""

    INITIAL_OMISSION = "INITIAL_OMISSION"
    MEDIAL_OMISSION = "MEDIAL_OMISSION"
    CODA_OMISSION = "CODA_OMISSION"
    CLUSTER_OMISSION = "CLUSTER_OMISSION"


class InsertionKind(StrEnum):
    """Sub-tag for `INSERTION` — what kind of segment was inserted."""

    VOWEL_EPENTHESIS = "VOWEL_EPENTHESIS"
    GLIDE_INSERTION = "GLIDE_INSERTION"
    CONSONANT_INSERTION = "CONSONANT_INSERTION"


# ---------- Part II-B. Error domain ----------


class ErrorDomain(StrEnum):
    """Phonological domain the error affects. Orthogonal to `ErrorForm`."""

    SEGMENTAL_CONSONANT = "SEGMENTAL_CONSONANT"
    SEGMENTAL_VOWEL = "SEGMENTAL_VOWEL"
    SUPRASEGMENTAL_PROSODY = "SUPRASEGMENTAL_PROSODY"
    SUPRASEGMENTAL_SYLLABLE_STRUCTURE = "SUPRASEGMENTAL_SYLLABLE_STRUCTURE"
    PHONOLOGICAL_RULE_NONAPPLICATION = "PHONOLOGICAL_RULE_NONAPPLICATION"
    PHONOLOGICAL_RULE_OVERAPPLICATION = "PHONOLOGICAL_RULE_OVERAPPLICATION"


class ConsonantSubdomain(StrEnum):
    """Sub-tag for `SEGMENTAL_CONSONANT`."""

    LARYNGEAL_3WAY = "LARYNGEAL_3WAY"
    LIQUID_VARIANT = "LIQUID_VARIANT"
    CODA_RELEASE = "CODA_RELEASE"
    SIBILANT = "SIBILANT"


class VowelSubdomain(StrEnum):
    """Sub-tag for `SEGMENTAL_VOWEL`."""

    MONOPHTHONG = "MONOPHTHONG"
    DIPHTHONG_GLIDE = "DIPHTHONG_GLIDE"
    VOWEL_QUALITY = "VOWEL_QUALITY"


# ---------- Part II-C. L1 signature errors ----------


class L1Signature(StrEnum):
    """L1-specific error patterns at high fossilization risk.

    Member name is `<L1>_<PATTERN>`; the value is identical. The prefix
    (`ZH`/`JA`/`VI`) is the `L1` *member name*, not its serialized value
    (which mirrors BE's NationalCode: `CHINA`/`JAPAN`/`VIETNAM`).
    """

    # Mandarin (7 original + 5 new)
    ZH_LARYNGEAL_3WAY_CONFUSION = "ZH_LARYNGEAL_3WAY_CONFUSION"
    ZH_CODA_OBSTRUENT_LOSS = "ZH_CODA_OBSTRUENT_LOSS"
    ZH_CODA_NASAL_CONFUSION = "ZH_CODA_NASAL_CONFUSION"
    ZH_LIQUID_RETROFLEX = "ZH_LIQUID_RETROFLEX"
    ZH_VOWEL_EO_O_MERGER = "ZH_VOWEL_EO_O_MERGER"
    ZH_VOWEL_EU_U_MERGER = "ZH_VOWEL_EU_U_MERGER"
    ZH_TONAL_INTERFERENCE = "ZH_TONAL_INTERFERENCE"
    # WS3 expansion — common patterns observed in Mandarin L2 learners.
    ZH_CODA_NASAL_MERGE_N_NG = "ZH_CODA_NASAL_MERGE_N_NG"
    ZH_LIQUID_NASAL_CONFUSION = "ZH_LIQUID_NASAL_CONFUSION"
    ZH_ASPIRATION_DEFICIT = "ZH_ASPIRATION_DEFICIT"
    ZH_VOWEL_EO_EU_CONFUSION = "ZH_VOWEL_EO_EU_CONFUSION"
    ZH_FINAL_STOP_RELEASE = "ZH_FINAL_STOP_RELEASE"

    # Japanese (8 original + 5 new)
    JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE = "JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE"
    JA_LARYNGEAL_3WAY_CONFUSION = "JA_LARYNGEAL_3WAY_CONFUSION"
    JA_LIQUID_LATERAL = "JA_LIQUID_LATERAL"
    JA_SIBILANT_TENSE_CONFUSION = "JA_SIBILANT_TENSE_CONFUSION"
    JA_VOWEL_EO_O_MERGER = "JA_VOWEL_EO_O_MERGER"
    JA_VOWEL_EU_U_MERGER = "JA_VOWEL_EU_U_MERGER"
    JA_GLIDE_DROP = "JA_GLIDE_DROP"
    JA_MORA_TIMING = "JA_MORA_TIMING"
    # WS3 expansion — patterns observed in Japanese L2 learners.
    JA_CODA_NASAL_TO_N = "JA_CODA_NASAL_TO_N"
    JA_HEAVY_ASPIRATION = "JA_HEAVY_ASPIRATION"
    JA_TENSE_AS_PLAIN = "JA_TENSE_AS_PLAIN"
    JA_VOWEL_WI_MERGER = "JA_VOWEL_WI_MERGER"
    JA_INITIAL_PLAIN_VOICING = "JA_INITIAL_PLAIN_VOICING"

    # Vietnamese (8 original + 5 new)
    VI_INITIAL_PLAIN_VOICED = "VI_INITIAL_PLAIN_VOICED"
    VI_TENSE_CONSONANT_FAILURE = "VI_TENSE_CONSONANT_FAILURE"
    VI_CODA_LIQUID_LOSS = "VI_CODA_LIQUID_LOSS"
    VI_NORTHERN_R_FRICATIVE = "VI_NORTHERN_R_FRICATIVE"
    VI_CODA_NASAL_MERGER = "VI_CODA_NASAL_MERGER"
    VI_VOWEL_BACK_MERGER = "VI_VOWEL_BACK_MERGER"
    VI_DIPHTHONG_UI_FAILURE = "VI_DIPHTHONG_UI_FAILURE"
    VI_TONAL_INTERFERENCE = "VI_TONAL_INTERFERENCE"
    # WS3 expansion — patterns observed in Vietnamese L2 learners.
    VI_CODA_OBSTRUENT_GLOTTAL = "VI_CODA_OBSTRUENT_GLOTTAL"
    VI_ASPIRATION_DEFICIT = "VI_ASPIRATION_DEFICIT"
    VI_DIPHTHONG_SIMPLIFICATION = "VI_DIPHTHONG_SIMPLIFICATION"
    VI_SIBILANT_FRICATIVE_FAILURE = "VI_SIBILANT_FRICATIVE_FAILURE"
    VI_VOWEL_QUALITY_LAX = "VI_VOWEL_QUALITY_LAX"

    @property
    def l1(self) -> L1:
        return L1[self.value.split("_", 1)[0]]
