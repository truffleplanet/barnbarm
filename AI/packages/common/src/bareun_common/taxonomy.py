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
    # Track-W (2026-05-19): canonical phoneme was matched (alignment op=equal)
    # but the ASR posterior at that position is much lower than the native
    # baseline — the model is "less sure" about the realization. Trigger for
    # the foreignness signal layer (see AI/docs/foreignness-signal-2026-05-19.md).
    # K-SAMPA can't pin a specific foreign articulation, so we surface this
    # as a soft "less clear here" hint rather than a categorical substitution.
    LOW_CONFIDENCE_ARTICULATION = "LOW_CONFIDENCE_ARTICULATION"


# ---------- Track-W: ASR confidence band ----------


class ConfidenceBand(StrEnum):
    """Discretized ASR posterior at a canonical phoneme position.

    Bands are derived from Track-U's demo-flow validation
    (``AI/docs/demo-flow-validation-2026-05-19.md``) where the native vs L2
    posterior distribution was profiled across 90 utterances / 3273 aligned
    positions. The cutoffs (0.95 / 0.7 / 0.5) match the boundaries Track-U
    used to bucket B-class (subtle articulation) and C-class (foreign-only
    signal) cases.

    Semantic mapping (for downstream consumers, *not* shown to the learner):

    | Band         | Posterior range | Track-U interpretation |
    |--------------|-----------------|------------------------|
    | ``HIGH``     | ``>= 0.95``     | Clean realization. Native % posterior ≈ 0.989 mean. |
    | ``MEDIUM``   | ``0.7 – 0.95``  | Mildly imprecise. Native cohort spends ≈ 1.4% of positions below 0.7. |
    | ``LOW``      | ``0.5 – 0.7``   | Subtle articulation (B-class). L2 native gap ≈ +0.43. |
    | ``VERY_LOW`` | ``< 0.5``       | Foreign-only signal (C-class). Both realized and canon posteriors low; native gap ≈ +0.54. |
    """

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    VERY_LOW = "VERY_LOW"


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

    # Mandarin (7 original + 5 new + 2 cycle-3)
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
    # Cycle-3 additions (2026-05-19): ZH onset laryngeal overshoot 평음→경음/격음.
    # `ZH_LARYNGEAL_3WAY_CONFUSION`은 어떤 방향이든 잡지만 specificity가 낮아
    # 평음→경음 onset 패턴을 더 구체적으로 잡기 위해 별도 시그니처.
    ZH_ONSET_LARYNGEAL_OVERSHOOT = "ZH_ONSET_LARYNGEAL_OVERSHOOT"
    # Cycle-3 additions (2026-05-19): ZH ㅜ↔ㅗ rounded-pair height merger.
    # `ZH_VOWEL_EO_O_MERGER`(vv↔oo)와 `ZH_VOWEL_EU_U_MERGER`(xx↔uu)에서 빠진
    # 원순 모음 고·중 혼동(uu↔oo). VI_VOWEL_HEIGHT_MERGER의 ZH 평행 시그니처.
    ZH_VOWEL_HEIGHT_MERGER = "ZH_VOWEL_HEIGHT_MERGER"
    # Cycle-4 additions (2026-05-19): ZH 글라이드 드롭 (이중모음 → 단모음).
    # JA_GLIDE_DROP의 ZH 평행 시그니처. n=500 ZH cohort 미커버 78건 (canon ∈
    # DIPHTHONGS, realized ∈ MONOPHTHONGS). 중국어 학습자도 한국어 ya/yv/yo/yu/
    # wa/we/wi/wv 같은 이중모음의 활음을 자주 누락한다.
    ZH_GLIDE_DROP = "ZH_GLIDE_DROP"
    # Cycle-5 additions (2026-05-19): ZH ㅡ 탈락/대체 (xx OMISSION or SUB→ㅓ/ㅣ).
    # 중국어 普通话에 한국어 ㅡ[ɯ]에 직접 대응하는 모음이 없어서 학습자가
    # ㅡ를 탈락(OMISSION)시키거나 ㅓ/ㅣ로 대체(SUBSTITUTION)하는 현상.
    # n=500 ZH cohort 미커버: OMISSION 65+33=98건, SUB xx→vv/ii 16건.
    ZH_VOWEL_EU_OMISSION = "ZH_VOWEL_EU_OMISSION"
    # Cycle-5 additions (2026-05-19): ZH 전설 모음 평탄화 (xx/uu → ii).
    # JA_VOWEL_FRONT_MERGER의 ZH 평행. 중국어 표준어 学習者도 ㅡ·ㅜ가 한국어
    # 만큼 명확하지 않아 전설 고모음 ㅣ로 평탄화하는 패턴이 관찰된다.
    # n=500 ZH cohort 미커버: xx→ii 16건.
    ZH_VOWEL_FRONT_MERGER = "ZH_VOWEL_FRONT_MERGER"

    # Japanese (8 original + 5 new + 1 cycle-3)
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
    # Cycle-3 additions (2026-05-19): JA 종성 비음 탈락 (nn/mm/ng → ε).
    # `JA_CODA_NASAL_TO_N`은 mm/ng → nn 치환만 잡으므로 비음 자체가 누락된
    # 케이스를 별도 시그니처로. JA 학습자는 받침 비음을 매우 약하게 산출하므로
    # 매번 nn 으로 통일되기 전에 ASR이 탈락으로 잡는 경우가 많음.
    JA_CODA_NASAL_OMISSION = "JA_CODA_NASAL_OMISSION"
    # Cycle-4 additions (2026-05-19): JA 종성 비음의 후설화 (nn → ng coda).
    # `JA_CODA_NASAL_TO_N`(mm/ng → nn)의 반대 방향. 일본어 ん의 자유로운
    # 동화 양상이 한국어 받침 ㄴ을 ㅇ으로 후설화시키는 현상으로 표면화된다.
    # n=500 JA cohort 미커버 49건 (모두 coda nn→ng).
    JA_CODA_NASAL_FRONTING = "JA_CODA_NASAL_FRONTING"
    # Cycle-4 additions (2026-05-19): JA 모음 전설 평탄화 (xx/uu → ii).
    # 일본어에는 한국어 ㅡ가 결핍돼 있고 ㅜ도 한국어와 미세히 다른 中設 [ɯ]
    # 라서 학습자가 모호한 모음을 ㅣ(전설 고모음)로 평탄화하는 양상.
    # `JA_VOWEL_EU_U_MERGER`(xx↔uu)와는 다른 음운 현상이라 별도 시그니처.
    # n=500 JA cohort 미커버 34건 (xx→ii 14건 + uu→ii 20건).
    JA_VOWEL_FRONT_MERGER = "JA_VOWEL_FRONT_MERGER"
    # Cycle-5 additions (2026-05-19): JA 어말 ㄴ/ㅇ → ㅁ coda transfer.
    # 일본어 ん은 /p,b/ 앞에서 [m]으로 동화한다. JA 학습자가 이 동화 규칙을
    # 한국어 받침에도 적용해 coda nn/ng를 mm으로 발음하는 현상.
    # n=500 JA cohort 미커버: coda nn→mm 25건.
    # JA_CODA_NASAL_TO_N(mm/ng → nn)과는 방향·canon이 달라 충돌 없음.
    JA_CODA_NASAL_TO_M = "JA_CODA_NASAL_TO_M"
    # ja-epenthesis-uu 후속 (2026-05-21): JA 종성 폐쇄음 탈락 (p0/t0/k0 → ε 또는
    # 모음으로 대체). 일본어는 개음절 위주라 한국어 받침 폐쇄음을 산출하지 못하고
    # 탈락시키거나 모음을 첨가해 개음절로 복구한다. jiwer 최소편집거리가 종성
    # 폐쇄음+첨가모음을 종성→모음 SUBSTITUTION 한 칸으로 접어버려(예: 밥 → 바브
    # 가 p0→xx 치환으로 정렬됨) 기존 JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE(INSERTION
    # 한정)이 못 잡던 형태. ZH_CODA_OBSTRUENT_LOSS의 JA 평행 시그니처로, 순수
    # 탈락(OMISSION)과 모음 대체(SUBSTITUTION) 둘 다 커버.
    JA_CODA_OBSTRUENT_LOSS = "JA_CODA_OBSTRUENT_LOSS"

    # Vietnamese (8 original + 5 new + 1 matcher-booster)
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
    # Matcher-booster: onset plain → tense/aspirated (overshoot).
    # VI_TENSE_CONSONANT_FAILURE covers the *opposite* direction
    # (tense → plain/aspirated); this covers plain → tense/aspirated.
    VI_ONSET_LARYNGEAL_OVERSHOOT = "VI_ONSET_LARYNGEAL_OVERSHOOT"
    # Cycle-2 additions.
    # Coda nasal omission: 종성 비음(ㄴ/ㅁ/ㅇ) 탈락. SUBSTITUTION만 있던
    # VI_CODA_NASAL_MERGER에 OMISSION 형태를 추가하기 위한 패턴으로 기존
    # 시그니처 자체에 새 L1Pattern을 달아 처리 — 별도 enum 불필요.
    # Vowel height merger: ㅜ↔ㅗ (rounded pair) 및 ㅔ↔ㅣ (front pair) 혼동.
    # VI_VOWEL_BACK_MERGER(ㅓ/ㅡ/ㅗ/ㅏ)와 구별: 이쪽은 동일 조음 위치 내
    # 고·중 높이 혼동이며 후설성이 아닌 원순성/전설성이 관건.
    VI_VOWEL_HEIGHT_MERGER = "VI_VOWEL_HEIGHT_MERGER"

    @property
    def l1(self) -> L1:
        return L1[self.value.split("_", 1)[0]]
