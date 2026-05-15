"""L1-specific error pattern matchers (Part II-C of the diagnosis taxonomy).

For each ZH / JA / VI signature in :class:`L1Signature` we encode the
phonemic shape of the error as a :class:`L1Pattern`. The matcher walks
patterns in declaration order; the first one that fits wins. Tonal /
prosodic signatures (``*_TONAL_INTERFERENCE``, ``JA_MORA_TIMING``) need
F0/duration features the phoneme ASR doesn't expose, so they're listed
but never fire from this module — they're placeholders for a future
prosody-aware matcher.

Inputs come from :class:`bareun_scoring.diagnosis.DiagnosedError`. The
matcher only reads attributes already on the diagnosis output (op shape,
phoneme identities, syllable position) plus the learner's L1 — so adding
an L1 doesn't require touching scoring.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

from bareun_common.taxonomy import (
    L1,
    ErrorForm,
    L1Signature,
)
from bareun_scoring.diagnosis import DiagnosedError, SyllablePosition
from bareun_scoring.phoneme_features import (
    DIPHTHONGS,
    GLIDE_OF,
    LARYNGEAL_GROUP_OF,
    LARYNGEAL_SLOT_OF,
    NASALS,
    SIBILANTS,
    is_obstruent,
    is_vowel,
)

# ---------- Phoneme sets used in matching predicates ----------

# All laryngeal stops/affricates (the 12 members of LARYNGEAL_TRIPLETS).
PLAIN_OBSTRUENTS: Final[frozenset[str]] = frozenset({"k0", "t0", "p0", "c0"})
TENSE_OBSTRUENTS: Final[frozenset[str]] = frozenset({"kk", "tt", "pp", "cc"})
ASPIRATED_OBSTRUENTS: Final[frozenset[str]] = frozenset({"kh", "th", "ph", "ch"})

# Syllable-final obstruents that appear as 7-coda neutralized forms.
CODA_OBSTRUENTS: Final[frozenset[str]] = frozenset({"k0", "t0", "p0"})

# Vowel back-merger targets used by VI_VOWEL_BACK_MERGER.
BACK_VOWELS_MERGED: Final[frozenset[str]] = frozenset({"vv", "xx", "oo"})


# ---------- Pattern definition ----------


@dataclass(frozen=True)
class L1Pattern:
    """Declarative description of when an error matches an L1 signature.

    Each pattern field is optional; ``None`` means "any". A pattern
    matches an error iff every set field is consistent with the error.
    Put more-specific patterns earlier — the first match wins.
    """

    signature: L1Signature
    l1: L1
    # Required error_form. None = any.
    form: ErrorForm | None = None
    # Required canonical phoneme identity (or set membership).
    canon_in: frozenset[str] | None = None
    # Required realized phoneme identity. ``""`` accepted for omissions
    # (realized side is None) — encoded as the literal None match.
    realized_in: frozenset[str] | None = None
    realized_is_none: bool = False
    # Required syllable position of the canonical phoneme.
    position_in: frozenset[SyllablePosition] = field(default_factory=frozenset)
    # Specificity score — higher = preferred when multiple patterns match.
    # Patterns with concrete phoneme sets get a bump; the catch-all 3-way
    # confusion at score 1 lets per-coda etc. variants override it.
    specificity: int = 1

    def matches(self, err: DiagnosedError) -> bool:
        if self.l1 is not None:
            pass  # l1 filtering handled by caller via `for_l1`
        if self.form is not None and err.tags.error_form != self.form:
            return False
        if self.canon_in is not None and (err.op.canon not in self.canon_in):
            return False
        if self.realized_is_none:
            if err.op.realized is not None:
                return False
        elif self.realized_in is not None:
            if err.op.realized not in self.realized_in:
                return False
        if self.position_in:
            if err.canonical_syllable_position not in self.position_in:
                return False
        return True


# ---------- Pattern catalog ----------

# Order roughly mirrors Part II-C; specificity_breaks ties.

PATTERNS: Final[tuple[L1Pattern, ...]] = (
    # ===== Mandarin (ZH) =====

    # Coda obstruent loss: 종성 [k0/t0/p0]이 사라지거나 모음으로 대체됨.
    L1Pattern(
        signature=L1Signature.ZH_CODA_OBSTRUENT_LOSS,
        l1=L1.ZH,
        form=ErrorForm.OMISSION,
        canon_in=CODA_OBSTRUENTS,
        position_in=frozenset({"coda"}),
        realized_is_none=True,
        specificity=4,
    ),
    L1Pattern(
        # Same shape but the coda was replaced by a vowel — also typical.
        signature=L1Signature.ZH_CODA_OBSTRUENT_LOSS,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=CODA_OBSTRUENTS,
        position_in=frozenset({"coda"}),
        # any vowel realized in coda position → loss
        realized_in=frozenset({"aa", "ee", "ii", "oo", "uu", "vv", "xx"}),
        specificity=4,
    ),

    # Coda nasal confusion: 종성 [ng] ↔ [nn] / [mm].
    L1Pattern(
        signature=L1Signature.ZH_CODA_NASAL_CONFUSION,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=NASALS,
        realized_in=NASALS,
        position_in=frozenset({"coda"}),
        specificity=4,
    ),

    # Liquid retroflex: ㄹ을 다른 자음으로 / 종성 ㄹ 탈락. 자음군에서 정확한
    # 권설음을 잡진 못해도 LIQUID_VARIANT 카테고리는 신호.
    L1Pattern(
        signature=L1Signature.ZH_LIQUID_RETROFLEX,
        l1=L1.ZH,
        form=ErrorForm.OMISSION,
        canon_in=frozenset({"ll"}),
        position_in=frozenset({"coda"}),
        realized_is_none=True,
        specificity=3,
    ),
    L1Pattern(
        signature=L1Signature.ZH_LIQUID_RETROFLEX,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"ll"}),
        specificity=3,
    ),

    # ㅓ→ㅗ merger.
    L1Pattern(
        signature=L1Signature.ZH_VOWEL_EO_O_MERGER,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"vv"}),
        realized_in=frozenset({"oo"}),
        specificity=4,
    ),
    # ㅡ→ㅜ merger.
    L1Pattern(
        signature=L1Signature.ZH_VOWEL_EU_U_MERGER,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"xx"}),
        realized_in=frozenset({"uu"}),
        specificity=4,
    ),

    # Onset 3-way laryngeal confusion (catch-all; lower specificity so
    # the more specific patterns above win on overlap).
    L1Pattern(
        signature=L1Signature.ZH_LARYNGEAL_3WAY_CONFUSION,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=PLAIN_OBSTRUENTS | TENSE_OBSTRUENTS | ASPIRATED_OBSTRUENTS,
        realized_in=PLAIN_OBSTRUENTS | TENSE_OBSTRUENTS | ASPIRATED_OBSTRUENTS,
        position_in=frozenset({"onset"}),
        specificity=2,
    ),

    # ===== Japanese (JA) =====

    # 가장 결정적: 종성 자음 + 모음 epenthesis (책 → tÉʰÉkɯ).
    # diagnosis 입력에서 INSERTION + realized=모음 + 직전 canonical=coda 이어야.
    # 우리는 op 단독으로 직전 coda를 보지 않으므로 단순화: INSERTION + 모음.
    L1Pattern(
        signature=L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE,
        l1=L1.JA,
        form=ErrorForm.INSERTION,
        realized_in=frozenset({"xx", "oo"}),
        specificity=5,
    ),

    # Sibilant tense confusion: ㅆ ↔ ㅅ.
    L1Pattern(
        signature=L1Signature.JA_SIBILANT_TENSE_CONFUSION,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=SIBILANTS,
        realized_in=SIBILANTS,
        specificity=4,
    ),

    # Liquid lateral: 종성 ㄹ 탈락 또는 ㄹ→다른 자음.
    L1Pattern(
        signature=L1Signature.JA_LIQUID_LATERAL,
        l1=L1.JA,
        form=ErrorForm.OMISSION,
        canon_in=frozenset({"ll"}),
        position_in=frozenset({"coda"}),
        realized_is_none=True,
        specificity=3,
    ),
    L1Pattern(
        signature=L1Signature.JA_LIQUID_LATERAL,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"ll"}),
        specificity=3,
    ),

    # ㅓ→ㅗ merger.
    L1Pattern(
        signature=L1Signature.JA_VOWEL_EO_O_MERGER,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"vv"}),
        realized_in=frozenset({"oo"}),
        specificity=4,
    ),
    # ㅡ→ㅜ merger.
    L1Pattern(
        signature=L1Signature.JA_VOWEL_EU_U_MERGER,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"xx"}),
        realized_in=frozenset({"uu"}),
        specificity=4,
    ),

    # Glide drop: 이중모음 → 단모음 (canonical=ya/wa/.., realized=aa/ee/..).
    L1Pattern(
        signature=L1Signature.JA_GLIDE_DROP,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=DIPHTHONGS,
        realized_in=frozenset({"aa", "ee", "ii", "oo", "uu", "vv", "xx"}),
        specificity=4,
    ),

    # Onset 3-way laryngeal confusion.
    L1Pattern(
        signature=L1Signature.JA_LARYNGEAL_3WAY_CONFUSION,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=PLAIN_OBSTRUENTS | TENSE_OBSTRUENTS | ASPIRATED_OBSTRUENTS,
        realized_in=PLAIN_OBSTRUENTS | TENSE_OBSTRUENTS | ASPIRATED_OBSTRUENTS,
        position_in=frozenset({"onset"}),
        specificity=2,
    ),

    # ===== Vietnamese (VI) =====

    # CODA LIQUID LOSS — VI 시그니처 1번. 가장 우선.
    L1Pattern(
        signature=L1Signature.VI_CODA_LIQUID_LOSS,
        l1=L1.VI,
        form=ErrorForm.OMISSION,
        canon_in=frozenset({"ll"}),
        position_in=frozenset({"coda"}),
        realized_is_none=True,
        specificity=5,
    ),
    L1Pattern(
        signature=L1Signature.VI_CODA_LIQUID_LOSS,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"ll"}),
        position_in=frozenset({"coda"}),
        # 종성 ㄹ을 비음/모음으로
        realized_in=NASALS | frozenset({"aa", "ee", "ii", "oo", "uu", "vv", "xx"}),
        specificity=5,
    ),

    # Northern VI /r/ → fricative: 어두 ㄹ을 [s]/[z] 계열 마찰음으로.
    # K-SAMPA에는 /z/가 없으므로 ASR이 이를 sibilant({s0, ss}) 로 잡는 케이스를
    # 표적. coda 위치는 VI_CODA_LIQUID_LOSS가 처리하므로 onset 한정.
    L1Pattern(
        signature=L1Signature.VI_NORTHERN_R_FRICATIVE,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"ll"}),
        realized_in=SIBILANTS,
        position_in=frozenset({"onset"}),
        specificity=5,
    ),

    # Tense consonant failure: 경음 → 평음/격음.
    L1Pattern(
        signature=L1Signature.VI_TENSE_CONSONANT_FAILURE,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=TENSE_OBSTRUENTS | frozenset({"ss"}),
        realized_in=PLAIN_OBSTRUENTS | ASPIRATED_OBSTRUENTS | frozenset({"s0"}),
        specificity=5,
    ),

    # Coda nasal merger: 종성 nn↔ng / t0→k0.
    L1Pattern(
        signature=L1Signature.VI_CODA_NASAL_MERGER,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=NASALS,
        realized_in=NASALS,
        position_in=frozenset({"coda"}),
        specificity=4,
    ),
    L1Pattern(
        signature=L1Signature.VI_CODA_NASAL_MERGER,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"t0", "k0"}),
        realized_in=frozenset({"t0", "k0"}),
        position_in=frozenset({"coda"}),
        specificity=4,
    ),

    # ㅢ failure: xi → ii / uu / xx.
    L1Pattern(
        signature=L1Signature.VI_DIPHTHONG_UI_FAILURE,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"xi"}),
        realized_in=frozenset({"ii", "uu", "xx"}),
        specificity=5,
    ),

    # Vowel back merger: ㅓ↔ㅡ↔ㅗ 의 임의 변환.
    L1Pattern(
        signature=L1Signature.VI_VOWEL_BACK_MERGER,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=BACK_VOWELS_MERGED,
        realized_in=BACK_VOWELS_MERGED,
        specificity=3,
    ),

    # Initial plain → voiced: 우리 K-SAMPA에는 voiced 자체가 없음. ASR이
    # plain으로 잡을 가능성이 큼 → 거의 무발생. 일단 패턴은 정의해두고,
    # 실 매칭은 GOP 도입 후 기대.
    L1Pattern(
        signature=L1Signature.VI_INITIAL_PLAIN_VOICED,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=PLAIN_OBSTRUENTS,
        realized_in=PLAIN_OBSTRUENTS,
        position_in=frozenset({"onset"}),
        specificity=1,
    ),

    # ===== WS3 expansion: ZH =====

    # Coda nasal merge n↔ng specifically (중국어 어말 [n]/[ŋ] 변별 약화).
    # 일반 ZH_CODA_NASAL_CONFUSION(specificity 4)은 nn↔mm 같은 모든 조합을
    # 흡수하므로 더 높은 specificity로 n↔ng만 따로 잡음.
    L1Pattern(
        signature=L1Signature.ZH_CODA_NASAL_MERGE_N_NG,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"nn", "ng"}),
        realized_in=frozenset({"nn", "ng"}),
        position_in=frozenset({"coda"}),
        specificity=5,
    ),

    # Liquid ↔ nasal substitution (ㄹ↔ㄴ). 중국어에는 종성 ㄹ이 없고 ㄴ과
    # 어두에서 비변별적 — onset/coda 모두 동작.
    L1Pattern(
        signature=L1Signature.ZH_LIQUID_NASAL_CONFUSION,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"ll"}),
        realized_in=frozenset({"nn"}),
        specificity=4,
    ),
    L1Pattern(
        signature=L1Signature.ZH_LIQUID_NASAL_CONFUSION,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"nn"}),
        realized_in=frozenset({"ll"}),
        specificity=4,
    ),

    # Aspiration deficit: 격음 → 평음. 중국어에는 격음이 있으나 한국어보다
    # 약하게 산출되어 평음으로 잡히는 경우가 많음.
    L1Pattern(
        signature=L1Signature.ZH_ASPIRATION_DEFICIT,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=ASPIRATED_OBSTRUENTS,
        realized_in=PLAIN_OBSTRUENTS,
        position_in=frozenset({"onset"}),
        specificity=5,
    ),

    # ㅓ↔ㅡ 혼동: 둘 다 비원순 모음이고 중국어 학습자에게 둘 다 어려운
    # 변별이라 서로 교체되는 양상이 자주 관찰.
    L1Pattern(
        signature=L1Signature.ZH_VOWEL_EO_EU_CONFUSION,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"vv", "xx"}),
        realized_in=frozenset({"vv", "xx"}),
        specificity=5,
    ),

    # Final stop release: 종성 [k0/t0/p0]에 짧은 모음이 덧붙는 양상
    # (책 → [chxgx] 비슷). JA_VOWEL_EPENTHESIS와 형태는 같으나 중국어는
    # 모음 다양성이 더 커서 별도 시그니처로 둠.
    L1Pattern(
        signature=L1Signature.ZH_FINAL_STOP_RELEASE,
        l1=L1.ZH,
        form=ErrorForm.INSERTION,
        realized_in=frozenset({"xx", "uu", "vv", "ee"}),
        specificity=3,
    ),

    # ===== WS3 expansion: JA =====

    # Coda nasal → [n] (일본어 ん). 종성 ㅁ/ㅇ을 모두 ㄴ으로 통일하는 양상.
    # 더 일반적인 nn↔mm↔ng 조합을 좁혀 specific하게 잡음.
    L1Pattern(
        signature=L1Signature.JA_CODA_NASAL_TO_N,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"mm", "ng"}),
        realized_in=frozenset({"nn"}),
        position_in=frozenset({"coda"}),
        specificity=5,
    ),

    # Heavy aspiration: 평음 → 격음 (한국어 평음을 일본어 무성음처럼 강하게).
    L1Pattern(
        signature=L1Signature.JA_HEAVY_ASPIRATION,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=PLAIN_OBSTRUENTS,
        realized_in=ASPIRATED_OBSTRUENTS,
        position_in=frozenset({"onset"}),
        specificity=5,
    ),

    # Tense → plain: 한국어 경음(ㄲ/ㄸ/ㅃ/ㅉ)에 대응되는 일본어 음이 없어
    # 평음으로 산출. (VI_TENSE_CONSONANT_FAILURE의 일본어판.)
    L1Pattern(
        signature=L1Signature.JA_TENSE_AS_PLAIN,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=TENSE_OBSTRUENTS,
        realized_in=PLAIN_OBSTRUENTS,
        specificity=5,
    ),

    # ㅟ → ㅣ: 일본어 단모음 체계에 ㅟ(/wi/)에 정확히 대응되는 음이 없음.
    L1Pattern(
        signature=L1Signature.JA_VOWEL_WI_MERGER,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"wi"}),
        realized_in=frozenset({"ii", "uu"}),
        specificity=5,
    ),

    # Initial plain voicing: 한국어 어두 평음을 일본어 학습자가 탁음처럼
    # 유성으로 발음 → 청자 측에서는 경음으로 들리는 경우가 잦음. ASR이
    # 경음으로 잡으면 그 신호.
    L1Pattern(
        signature=L1Signature.JA_INITIAL_PLAIN_VOICING,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=PLAIN_OBSTRUENTS,
        realized_in=TENSE_OBSTRUENTS,
        position_in=frozenset({"onset"}),
        specificity=4,
    ),

    # ===== WS3 expansion: VI =====

    # Coda obstruent → glottal stop: 베트남어 종성은 비음/성문 폐쇄로
    # 단순화되는 경향. ASR이 종성 자체를 안 잡거나 다른 자음으로 잡는 양상.
    L1Pattern(
        signature=L1Signature.VI_CODA_OBSTRUENT_GLOTTAL,
        l1=L1.VI,
        form=ErrorForm.OMISSION,
        canon_in=CODA_OBSTRUENTS,
        position_in=frozenset({"coda"}),
        realized_is_none=True,
        specificity=4,
    ),
    L1Pattern(
        signature=L1Signature.VI_CODA_OBSTRUENT_GLOTTAL,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=CODA_OBSTRUENTS,
        realized_in=frozenset({"hh"}),
        position_in=frozenset({"coda"}),
        specificity=4,
    ),

    # Aspiration deficit: 격음 → 평음.
    L1Pattern(
        signature=L1Signature.VI_ASPIRATION_DEFICIT,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=ASPIRATED_OBSTRUENTS,
        realized_in=PLAIN_OBSTRUENTS,
        position_in=frozenset({"onset"}),
        specificity=5,
    ),

    # Diphthong simplification: 이중모음(ya/yo/wa/...) → 단모음, ㅢ를
    # 제외한 일반 케이스. ㅢ는 VI_DIPHTHONG_UI_FAILURE가 잡음.
    L1Pattern(
        signature=L1Signature.VI_DIPHTHONG_SIMPLIFICATION,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=DIPHTHONGS - frozenset({"xi"}),
        realized_in=frozenset({"aa", "ee", "ii", "oo", "uu", "vv", "xx"}),
        specificity=4,
    ),

    # Sibilant fricative failure: ㅅ/ㅆ을 마찰음이 아닌 파열·파찰음으로.
    L1Pattern(
        signature=L1Signature.VI_SIBILANT_FRICATIVE_FAILURE,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=SIBILANTS,
        realized_in=frozenset({"t0", "tt", "th", "c0", "cc", "ch"}),
        specificity=5,
    ),

    # Vowel quality lax: 모음 distortion 패턴. 베트남어는 모음 수가 많지만
    # 한국어 모음과 1:1 대응이 깨져 흐릿하게 들리는 경우. DISTORTION form.
    L1Pattern(
        signature=L1Signature.VI_VOWEL_QUALITY_LAX,
        l1=L1.VI,
        form=ErrorForm.DISTORTION,
        canon_in=frozenset({"aa", "ee", "ii", "oo", "uu", "vv", "xx"}),
        specificity=2,
    ),
)


# Tonal / prosodic patterns — present in the enum so feedback callers
# know they exist, but unmatchable from segment-level diagnoses alone.
# A future prosody-aware matcher can flip these on without touching
# the rest of the pipeline.
PROSODIC_SIGNATURES_NOT_MATCHED: Final[frozenset[L1Signature]] = frozenset({
    L1Signature.ZH_TONAL_INTERFERENCE,
    L1Signature.JA_MORA_TIMING,
    L1Signature.VI_TONAL_INTERFERENCE,
})


# ---------- Public API ----------


def match_l1_signature(error: DiagnosedError, l1: L1) -> L1Signature | None:
    """Return the most-specific L1Signature that fits ``error`` for the
    learner's ``l1``, or ``None`` if no pattern applies.

    Read-only; the caller is expected to attach the result to the
    error's :class:`DiagnosisTags` (which are immutable Pydantic models,
    so use ``.model_copy(update={...})``).
    """
    candidates = [
        pat for pat in PATTERNS if pat.l1 == l1 and pat.matches(error)
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.specificity, reverse=True)
    return candidates[0].signature


def attach_l1_signatures(
    errors: list[DiagnosedError], l1: L1
) -> list[DiagnosedError]:
    """Return a new list of errors with ``tags.l1_signature`` filled in.

    Errors that don't match any pattern keep ``l1_signature=None``.
    DiagnosedError is frozen so we rebuild each entry; the AlignOp and
    other context fields are passed through unchanged.
    """
    out: list[DiagnosedError] = []
    for err in errors:
        sig = match_l1_signature(err, l1)
        if sig is None:
            out.append(err)
            continue
        new_tags = err.tags.model_copy(update={"l1_signature": sig})
        out.append(
            DiagnosedError(
                op=err.op,
                tags=new_tags,
                canonical_syllable_index=err.canonical_syllable_index,
                canonical_syllable_position=err.canonical_syllable_position,
                asr_posterior=err.asr_posterior,
                canonical_posterior=err.canonical_posterior,
            )
        )
    return out


# Suppress unused-import lint — these remain importable for callers that
# extend the pattern list inline.
_ = (LARYNGEAL_GROUP_OF, LARYNGEAL_SLOT_OF, GLIDE_OF, is_obstruent, is_vowel)


__all__ = [
    "PATTERNS",
    "PROSODIC_SIGNATURES_NOT_MATCHED",
    "L1Pattern",
    "attach_l1_signatures",
    "match_l1_signature",
]
