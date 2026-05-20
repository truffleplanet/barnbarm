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
# ㅏ(aa) included: vv→aa (ㅓ→ㅏ) is the single largest uncovered substitution
# in the n=500 VI cohort (81 instances), as ㅓ is often realized as ㅏ by VI
# speakers whose L1 lacks the unrounded mid-back vowel contrast.
BACK_VOWELS_MERGED: Final[frozenset[str]] = frozenset({"vv", "xx", "oo", "aa"})

# Epenthetic vowels Japanese learners insert to repair Korean closed syllables
# into open ones. ``xx``(ㅡ) after most codas, ``uu``(ㅜ) for the う reflex,
# ``oo``(ㅗ) after ㄷ/ㅌ-class codas, and ``ii``(ㅣ) after sibilant codas
# (シ/チ → 이 epenthesis, e.g. 맛 → 마시). Used both for the pure INSERTION
# shape (coda retained + extra vowel) and for the C→V SUBSTITUTION shape that
# jiwer collapses a dropped-coda+epenthesis pair into (ja-epenthesis-uu 후속).
JA_EPENTHETIC_VOWELS: Final[frozenset[str]] = frozenset({"xx", "oo", "uu", "ii"})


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
    # Cycle 3: 종성 비음 탈락(nn/mm/ng → ε). n=100 ZH cohort에서 coda nn→ε
    # 21건, coda ng→ε 7건. VI cycle-2의 OMISSION 패턴 추가와 동일한 구조.
    # specificity=3: 위 SUBSTITUTION(4)보다 낮지만 OMISSION은 독립 form이라
    # 실제로는 겹치지 않음 — 방어적 설계.
    L1Pattern(
        signature=L1Signature.ZH_CODA_NASAL_CONFUSION,
        l1=L1.ZH,
        form=ErrorForm.OMISSION,
        canon_in=NASALS,
        position_in=frozenset({"coda"}),
        realized_is_none=True,
        specificity=3,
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

    # ㅓ↔ㅗ merger.  Cycle 3: 양방향 — n=100 ZH cohort에서 oo→vv 18건,
    # vv→oo 도 자주 발생. ZH 학습자는 한국어 ㅓ/ㅗ 변별을 양방향으로
    # 놓치므로 동일 시그니처에 통합.
    L1Pattern(
        signature=L1Signature.ZH_VOWEL_EO_O_MERGER,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"vv", "oo"}),
        realized_in=frozenset({"vv", "oo"}),
        specificity=4,
    ),
    # ㅡ↔ㅜ merger. 양방향.
    L1Pattern(
        signature=L1Signature.ZH_VOWEL_EU_U_MERGER,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"xx", "uu"}),
        realized_in=frozenset({"xx", "uu"}),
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
    # uu(ㅜ): 일본어 어말 첨가 모음 'う'의 대표 실현형. xx/oo와 함께 가장 빈번해
    # 추가 (예: "반갑습니다" → "반갑스무니다", "컵" → "커푸").
    # ii(ㅣ): シ/チ 계열 첨가 모음 (맛 → 마시). ja-epenthesis-uu 후속에서 추가.
    L1Pattern(
        signature=L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE,
        l1=L1.JA,
        form=ErrorForm.INSERTION,
        realized_in=JA_EPENTHETIC_VOWELS,
        specificity=5,
    ),
    # 종성 비음 + epenthesis 가 SUBSTITUTION 으로 접힌 형태 (안녕 → 안녀으: 종성
    # ㅇ(ng)이 모음 ㅡ(xx)로 정렬됨). jiwer 최소편집거리가 [..,ng] → [..,xx] 를
    # 종성→모음 치환 한 칸으로 만들기 때문에 위 INSERTION 패턴이 못 잡는다.
    # 비음 받침의 탈락+모음첨가는 폐쇄음과 음운 현상이 달라(JA_CODA_OBSTRUENT_LOSS
    # 가 아니라) 모음 첨가 시그니처로 본다 — 받침을 못 닫고 모음으로 열어버린
    # 동일한 모라 복구 동작이라 메시지("받침에서 멈춰라")가 그대로 들어맞는다.
    # JA_CODA_NASAL_TO_N/TO_M/FRONTING(realized∈비음)과는 realized 집합이
    # 분리(비음 vs 모음)되어 충돌 없음.
    L1Pattern(
        signature=L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=NASALS,
        realized_in=JA_EPENTHETIC_VOWELS,
        position_in=frozenset({"coda"}),
        specificity=5,
    ),

    # Coda obstruent loss: 종성 [k0/t0/p0]이 탈락하거나 모음으로 대체됨.
    # ZH_CODA_OBSTRUENT_LOSS의 JA 평행 시그니처 (ja-epenthesis-uu 후속). 일본어
    # 학습자는 받침 폐쇄음을 산출하지 못해 (1) 완전히 탈락시키거나(OMISSION),
    # (2) 첨가 모음으로 열어버려 jiwer가 종성→모음 SUBSTITUTION 으로 접는다
    # (밥 → 바브: p0→xx). 두 형태 모두 커버.
    # specificity=5: JA_VOWEL_EPENTHESIS(INSERTION, 5)와 동급이지만 canon/form이
    # 달라 동시 매칭 없음. onset 평음 시그니처(JA_HEAVY_ASPIRATION 등)는 realized가
    # 자음이라(모음 아님) 충돌 없음.
    L1Pattern(
        signature=L1Signature.JA_CODA_OBSTRUENT_LOSS,
        l1=L1.JA,
        form=ErrorForm.OMISSION,
        canon_in=CODA_OBSTRUENTS,
        position_in=frozenset({"coda"}),
        realized_is_none=True,
        specificity=5,
    ),
    L1Pattern(
        # 종성 폐쇄음이 첨가 모음으로 대체된 형태 (밥 → 바브: p0→xx).
        signature=L1Signature.JA_CODA_OBSTRUENT_LOSS,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=CODA_OBSTRUENTS,
        position_in=frozenset({"coda"}),
        realized_in=JA_EPENTHETIC_VOWELS,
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

    # ㅓ↔ㅗ merger.  Cycle 3: 양방향 — n=100 JA cohort에서 oo→vv 34건이
    # 가장 큰 미커버 패턴이었음. vv→oo 와 oo→vv 모두 한 시그니처로 통합.
    L1Pattern(
        signature=L1Signature.JA_VOWEL_EO_O_MERGER,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"vv", "oo"}),
        realized_in=frozenset({"vv", "oo"}),
        specificity=4,
    ),
    # ㅡ↔ㅜ merger. 양방향.
    L1Pattern(
        signature=L1Signature.JA_VOWEL_EU_U_MERGER,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"xx", "uu"}),
        realized_in=frozenset({"xx", "uu"}),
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
    # Coda nasal omission: 종성 비음(ㄴ/ㅁ/ㅇ) 탈락 (nn→ε, mm→ε, ng→ε).
    # n=500에서 98건. 44건은 RESYLLABIFICATION 등 음운 규칙과 연계된 케이스
    # (domain=PHONOLOGICAL_RULE_NONAPPLICATION)이지만, 종성 비음이 실현되지
    # 않은 사실 자체가 VI L1 오류의 신호이므로 함께 잡는다.
    # specificity=3: 위 SUBSTITUTION 패턴(4)보다 낮아 같은 오류에서
    # SUBSTITUTION이 이미 잡히면 우선된다. OMISSION은 독립적 form이라
    # 실제로는 겹치지 않지만 방어적 설계.
    L1Pattern(
        signature=L1Signature.VI_CODA_NASAL_MERGER,
        l1=L1.VI,
        form=ErrorForm.OMISSION,
        canon_in=NASALS,
        position_in=frozenset({"coda"}),
        realized_is_none=True,
        specificity=3,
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

    # ㅟ → ㅣ/ㅜ/ε: 일본어 단모음 체계에 ㅟ(/wi/)에 정확히 대응되는 음이 없음.
    # Cycle 3: SUBSTITUTION 패턴 외에 ASR이 wi를 잡지 못하고 탈락으로 잡는
    # 케이스도 있어 OMISSION 추가. 또한 realized 후보를 모음 전반으로 확장
    # (ii/uu 외에도 ee/aa 같은 monophthong 대체 가능).
    L1Pattern(
        signature=L1Signature.JA_VOWEL_WI_MERGER,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"wi"}),
        realized_in=frozenset({"ii", "uu", "ee", "vv", "xx"}),
        specificity=5,
    ),
    L1Pattern(
        signature=L1Signature.JA_VOWEL_WI_MERGER,
        l1=L1.JA,
        form=ErrorForm.OMISSION,
        canon_in=frozenset({"wi"}),
        realized_is_none=True,
        specificity=4,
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

    # Onset laryngeal overshoot: 어두 평음을 경음/격음으로 산출.
    # VI_TENSE_CONSONANT_FAILURE는 경음→평음/격음 (tense as realized → plain/asp),
    # 이 패턴은 정반대 — 평음 canonical이 경음/격음으로 실현.
    # 학습자가 평음의 적절한 기식·후두 긴장 수준을 조절하지 못해 강화된 범주로
    # 이동하는 현상. n=500에서 k0→kk(62), k0→kh(55), c0→ch(46), s0→ss(31)
    # 총 200+ 건이 미커버 상태.
    # specificity=4: VI_TENSE_CONSONANT_FAILURE(5)보다 낮아 충돌 시 TENSE_FAILURE가
    # 이기고, VI_INITIAL_PLAIN_VOICED(1)보다 높아 이 패턴이 우선.
    L1Pattern(
        signature=L1Signature.VI_ONSET_LARYNGEAL_OVERSHOOT,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=PLAIN_OBSTRUENTS | frozenset({"s0"}),
        realized_in=TENSE_OBSTRUENTS | ASPIRATED_OBSTRUENTS | frozenset({"ss"}),
        position_in=frozenset({"onset"}),
        specificity=4,
    ),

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

    # ===== Cycle-2 expansion: VI =====

    # Vowel height merger: ㅜ↔ㅗ 원순 고·중 혼동 (uu↔oo) 및 ㅔ↔ㅣ 전설 혼동
    # (ee↔ii). n=500 분석에서 uu→oo 52건, oo→uu 15건, ee→ii 30건,
    # ii→ee 9건 미커버.
    # VI_VOWEL_BACK_MERGER(vv/xx/oo/aa)와는 별개 — 이쪽은 원순성/전설성이
    # 공유된 쌍 내에서의 높이 혼동. uu와 oo는 둘 다 원순 모음이고 후설성은
    # 동일하여 back merger와 의미적으로 겹치지 않는다.
    # specificity=3: VI_VOWEL_BACK_MERGER(3)와 동등. 두 집합이 겹치지 않으므로
    # (uu/ee/ii는 BACK_VOWELS_MERGED에 없고, vv/xx/aa는 여기 없음) 충돌 없음.
    L1Pattern(
        signature=L1Signature.VI_VOWEL_HEIGHT_MERGER,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"uu", "oo"}),
        realized_in=frozenset({"uu", "oo"}),
        specificity=3,
    ),
    L1Pattern(
        signature=L1Signature.VI_VOWEL_HEIGHT_MERGER,
        l1=L1.VI,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"ee", "ii"}),
        realized_in=frozenset({"ee", "ii"}),
        specificity=3,
    ),

    # ===== Cycle-3 expansion: ZH =====

    # Onset laryngeal overshoot: 어두 평음(`k0/t0/p0/c0/s0`)을 경음/격음으로
    # 산출. ZH 학습자도 한국어 3-way 슬롯 중 경음/격음 측으로 자주 over-shoot
    # 함. n=100 ZH cohort 미커버 k0→kk(8), s0→ss(6) 등 14건.
    # VI_ONSET_LARYNGEAL_OVERSHOOT(VI, specificity=4)와 형태가 동일하지만
    # L1 필터링이 caller(`match_l1_signature`)에서 처리되므로 패턴 충돌 없음.
    # ZH_LARYNGEAL_3WAY_CONFUSION(specificity=2) 보다 높아 onset 평음→경음/격음
    # 케이스에서 더 구체적인 라벨로 우선 매칭된다. ZH_ASPIRATION_DEFICIT
    # (specificity=5, canon=ASP/realized=PLAIN)과는 방향 반대라 충돌 없음.
    L1Pattern(
        signature=L1Signature.ZH_ONSET_LARYNGEAL_OVERSHOOT,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=PLAIN_OBSTRUENTS | frozenset({"s0"}),
        realized_in=TENSE_OBSTRUENTS | ASPIRATED_OBSTRUENTS | frozenset({"ss"}),
        position_in=frozenset({"onset"}),
        specificity=4,
    ),

    # Vowel height merger: ㅜ↔ㅗ 원순 모음 고·중 혼동. VI_VOWEL_HEIGHT_MERGER
    # ZH 평행 시그니처. n=100 ZH cohort 에서 uu→oo 7건, oo→uu 6건 미커버.
    # ZH_VOWEL_EO_O_MERGER(vv↔oo)와 집합 중 oo가 겹치지만 canon_in/realized_in
    # 의 다른 쪽이 다름(uu vs vv) — 충돌 없음. specificity=3.
    L1Pattern(
        signature=L1Signature.ZH_VOWEL_HEIGHT_MERGER,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"uu", "oo"}),
        realized_in=frozenset({"uu", "oo"}),
        specificity=3,
    ),

    # ===== Cycle-3 expansion: JA =====

    # Coda nasal omission: 종성 비음(nn/mm/ng) 탈락. JA_CODA_NASAL_TO_N
    # (mm/ng → nn 치환)이 잡지 못하는 비음 자체의 OMISSION을 별도로 잡는다.
    # n=100 JA cohort 에서 coda nn→ε 16건, coda ng→ε 9건 미커버.
    # JA_LIQUID_LATERAL이 ll OMISSION 종성을 잡는 것과 평행한 구조.
    # specificity=4: JA_CODA_NASAL_TO_N(5)보다 낮지만 form이 OMISSION으로
    # 다르므로 실제 충돌 없음 — 방어적 설계.
    L1Pattern(
        signature=L1Signature.JA_CODA_NASAL_OMISSION,
        l1=L1.JA,
        form=ErrorForm.OMISSION,
        canon_in=NASALS,
        position_in=frozenset({"coda"}),
        realized_is_none=True,
        specificity=4,
    ),

    # ===== Cycle-4 expansion: ZH =====

    # Glide drop: 이중모음(ya/yv/yo/yu/wa/we/wi/wv/...) → 단모음. JA_GLIDE_DROP의
    # ZH 평행 시그니처. n=500 ZH cohort 미커풀 78건 (wv→vv 10, yv→vv 8, wa→aa 7,
    # ya→aa 6, yv→ee 6, yv→aa 6, yo→aa 5 등). 중국어 학습자도 한국어 활음을
    # 자주 누락한다.
    # specificity=4 (JA_GLIDE_DROP과 동일). L1 필터링은 caller(`match_l1_signature`)에서
    # 처리되므로 두 시그니처가 동시에 점화하는 일은 없음.
    # ZH_VOWEL_EO_O_MERGER 등 다른 ZH 모음 시그니처는 canon이 단모음이라 충돌 없음.
    L1Pattern(
        signature=L1Signature.ZH_GLIDE_DROP,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=DIPHTHONGS,
        realized_in=frozenset({"aa", "ee", "ii", "oo", "uu", "vv", "xx"}),
        specificity=4,
    ),

    # ===== Cycle-5 expansion: ZH =====

    # ZH_VOWEL_EU_OMISSION: ㅡ(xx) 탈락 — 중국어 표준어에 ㅡ에 해당하는 모음이
    # 없어 학습자가 xx를 발음하지 않거나(OMISSION) ㅓ/ㅣ로 대체하는 양상.
    # n=500 ZH cohort: OMISSION 98건, SUB xx→vv 16건, xx→ii 12건.
    # OMISSION 쪽이 압도적이므로 별도 시그니처로 분리. SUB 방향은 realized_in을
    # 좁혀 기존 ZH_VOWEL_EO_EU_CONFUSION(vv↔xx, specificity=5)와 충돌을 피함:
    #   - ZH_VOWEL_EO_EU_CONFUSION: canon={vv,xx}, realized={vv,xx} — ㅓ↔ㅡ 교환
    #   - ZH_VOWEL_EU_OMISSION(SUB): canon={xx}, realized={ii} — ㅡ→ㅣ 단방향만
    # 따라서 xx→vv는 EO_EU_CONFUSION(5)에, xx→ii는 EU_OMISSION(4)에 분리된다.
    L1Pattern(
        signature=L1Signature.ZH_VOWEL_EU_OMISSION,
        l1=L1.ZH,
        form=ErrorForm.OMISSION,
        canon_in=frozenset({"xx"}),
        realized_is_none=True,
        specificity=4,
    ),
    L1Pattern(
        # ㅡ → ㅣ substitution (ㅡ → ㅓ는 EO_EU_CONFUSION이 이미 커버)
        signature=L1Signature.ZH_VOWEL_EU_OMISSION,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"xx"}),
        realized_in=frozenset({"ii"}),
        specificity=4,
    ),

    # ZH_VOWEL_FRONT_MERGER: ㅜ/ㅡ → ㅣ. JA_VOWEL_FRONT_MERGER의 ZH 평행.
    # xx→ii는 ZH_VOWEL_EU_OMISSION(specificity=4)와 canon이 겹치지만 이쪽은
    # uu까지 포함(canon={xx,uu})하는 더 포괄적인 시그니처 후보. 우선순위를
    # EU_OMISSION과 동일한 4로 두면 두 패턴이 경쟁하여 xx→ii에서는
    # ZH_VOWEL_EU_OMISSION이 먼저 선언돼 있어 우선된다(declaration order).
    # uu→ii는 ZH_VOWEL_EU_U_MERGER(xx↔uu, specificity=4)와 canon 겹치지만
    # realized가 {ii}로 분리 — 충돌 없음.
    L1Pattern(
        signature=L1Signature.ZH_VOWEL_FRONT_MERGER,
        l1=L1.ZH,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"uu"}),
        realized_in=frozenset({"ii"}),
        specificity=4,
    ),

    # ===== Cycle-4 expansion: JA =====

    # Coda nasal fronting: 종성 ㄴ→ㅇ. JA_CODA_NASAL_TO_N(mm/ng → nn)의 반대
    # 방향이며 일본어 ん의 자유로운 동화 양상이 한국어 받침 ㄴ을 ㅇ으로 후설화하는
    # 패턴. n=500 JA cohort 미커버 49건 (전부 coda nn→ng).
    # specificity=6: JA_CODA_NASAL_TO_N(5)보다 높여 충돌 시 우선되도록 둔다.
    # 실제로는 canon이 다르므로(nn vs mm/ng) 동시 매칭은 발생하지 않지만
    # 의도된 우선순위를 명시한다.
    L1Pattern(
        signature=L1Signature.JA_CODA_NASAL_FRONTING,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"nn"}),
        realized_in=frozenset({"ng"}),
        position_in=frozenset({"coda"}),
        specificity=6,
    ),

    # Vowel front merger: ㅡ/ㅜ → ㅣ. 일본어에 한국어 ㅡ가 없고 일본어 ㅜ도
    # 한국어 ㅜ와 미세하게 다른 中設 [ɯ]라서 학습자가 모호한 모음을 ㅣ로
    # 평탄화한다. n=500 JA cohort 미커버 34건 (xx→ii 14건 + uu→ii 20건).
    # JA_VOWEL_EU_U_MERGER(canon∈{xx,uu}, realized∈{xx,uu})와 canon 집합이
    # 겹치지만 realized 집합이 분리({ii} ∩ {xx,uu} = ∅)되어 충돌 없음.
    # JA_GLIDE_DROP과는 canon이 분리(DIPHTHONGS vs {xx,uu}).
    # specificity=4 (EU_U_MERGER와 동일 — 같은 패턴 류).
    L1Pattern(
        signature=L1Signature.JA_VOWEL_FRONT_MERGER,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"xx", "uu"}),
        realized_in=frozenset({"ii"}),
        specificity=4,
    ),

    # ===== Cycle-5 expansion: JA =====

    # JA_CODA_NASAL_TO_M: 어말 ㄴ/ㅇ → ㅁ. 일본어 ん은 양순 자음(/p,b/) 앞
    # 위치에서 [m]으로 동화하며, 이 동화 규칙을 JA 학습자가 한국어 받침에도
    # 전이해 coda nn/ng를 mm으로 발음하는 현상.
    # n=500 JA cohort 미커버: coda nn→mm 25건.
    # JA_CODA_NASAL_TO_N(mm/ng → nn, specificity=5)과는 방향·canon이 반대:
    #   TO_N: canon={mm,ng}, realized={nn}
    #   TO_M: canon={nn,ng}, realized={mm}
    # 겹치는 (ng→mm) 케이스: TO_N canon={mm,ng}에는 ng가 포함되나 realized={nn}
    # 이고, TO_M은 realized={mm}이라 방향이 달라 충돌 없음.
    # JA_CODA_NASAL_FRONTING(nn→ng, specificity=6)과는 realized가 분리.
    # specificity=5: TO_N(5)와 동등 — 실제 canon이 달라 동시 매칭 없음.
    L1Pattern(
        signature=L1Signature.JA_CODA_NASAL_TO_M,
        l1=L1.JA,
        form=ErrorForm.SUBSTITUTION,
        canon_in=frozenset({"nn", "ng"}),
        realized_in=frozenset({"mm"}),
        position_in=frozenset({"coda"}),
        specificity=5,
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
        # H2 hotfix 2026-05-19 — forced_align_score was being dropped when
        # the L1 attach rebuilt the DiagnosedError, which broke the DISTORTION
        # path (Track 1) for L1-matched errors. Carry the field through.
        out.append(
            DiagnosedError(
                op=err.op,
                tags=new_tags,
                canonical_syllable_index=err.canonical_syllable_index,
                canonical_syllable_position=err.canonical_syllable_position,
                asr_posterior=err.asr_posterior,
                canonical_posterior=err.canonical_posterior,
                forced_align_score=err.forced_align_score,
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
