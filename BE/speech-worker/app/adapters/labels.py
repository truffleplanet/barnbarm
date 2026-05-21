"""L1Signature / PhonologicalProcess / Domain → 한국어 `feedback[].type` 라벨.

Single source of truth: [AI/docs/contracts/be-ai-contract.md] §`feedback[].type` 룩업.
Keep this file flat (plain dicts + small resolver) so it can be diffed
against the contract doc at a glance.
"""

from __future__ import annotations

from bareun_common.taxonomy import (
    ErrorDomain,
    L1Signature,
    PhonologicalProcess,
)


# ---------- L1 signatures (15 user-facing labels for 20 non-prosodic sigs) ----

L1_SIGNATURE_LABELS: dict[L1Signature, str] = {
    # 평·경·격 (3-way)
    L1Signature.ZH_LARYNGEAL_3WAY_CONFUSION: "평·경·격 구분",
    L1Signature.JA_LARYNGEAL_3WAY_CONFUSION: "평·경·격 구분",
    # 종성 폐쇄음
    L1Signature.ZH_CODA_OBSTRUENT_LOSS: "종성 폐쇄음",
    # 종성 비음
    L1Signature.ZH_CODA_NASAL_CONFUSION: "종성 비음",
    L1Signature.VI_CODA_NASAL_MERGER: "종성 비음",
    # ㄹ 발음 (어두/일반)
    L1Signature.ZH_LIQUID_RETROFLEX: "ㄹ 발음",
    L1Signature.JA_LIQUID_LATERAL: "ㄹ 발음",
    L1Signature.VI_NORTHERN_R_FRICATIVE: "ㄹ 발음",
    # 종성 ㄹ
    L1Signature.VI_CODA_LIQUID_LOSS: "종성 ㄹ",
    # 모음 합류
    L1Signature.ZH_VOWEL_EO_O_MERGER: "ㅓ·ㅗ 구분",
    L1Signature.JA_VOWEL_EO_O_MERGER: "ㅓ·ㅗ 구분",
    L1Signature.ZH_VOWEL_EU_U_MERGER: "ㅡ·ㅜ 구분",
    L1Signature.JA_VOWEL_EU_U_MERGER: "ㅡ·ㅜ 구분",
    L1Signature.VI_VOWEL_BACK_MERGER: "후설 모음 구분",
    # JA 특화
    L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE: "모음 첨가",
    L1Signature.JA_SIBILANT_TENSE_CONFUSION: "ㅅ·ㅆ 구분",
    L1Signature.JA_GLIDE_DROP: "이중모음 활음",
    # VI 특화
    L1Signature.VI_INITIAL_PLAIN_VOICED: "어두 평음",
    L1Signature.VI_TENSE_CONSONANT_FAILURE: "경음 발음",
    L1Signature.VI_DIPHTHONG_UI_FAILURE: "ㅢ 발음",
    # WS3 expansion — ZH
    L1Signature.ZH_CODA_NASAL_MERGE_N_NG: "종성 ㄴ·ㅇ 구분",
    L1Signature.ZH_LIQUID_NASAL_CONFUSION: "ㄹ·ㄴ 구분",
    L1Signature.ZH_ASPIRATION_DEFICIT: "격음 발음",
    L1Signature.ZH_VOWEL_EO_EU_CONFUSION: "ㅓ·ㅡ 구분",
    L1Signature.ZH_FINAL_STOP_RELEASE: "종성 마무리",
    # WS3 expansion — JA
    L1Signature.JA_CODA_NASAL_TO_N: "종성 비음",
    L1Signature.JA_HEAVY_ASPIRATION: "평음 발음",
    L1Signature.JA_TENSE_AS_PLAIN: "경음 발음",
    L1Signature.JA_VOWEL_WI_MERGER: "ㅟ 발음",
    L1Signature.JA_INITIAL_PLAIN_VOICING: "어두 평음",
    # WS3 expansion — VI
    L1Signature.VI_CODA_OBSTRUENT_GLOTTAL: "종성 폐쇄음",
    L1Signature.VI_ASPIRATION_DEFICIT: "격음 발음",
    L1Signature.VI_DIPHTHONG_SIMPLIFICATION: "이중모음 활음",
    L1Signature.VI_SIBILANT_FRICATIVE_FAILURE: "ㅅ 발음",
    L1Signature.VI_VOWEL_QUALITY_LAX: "모음 또렷이",
    L1Signature.VI_ONSET_LARYNGEAL_OVERSHOOT: "어두 평음 강화",
    # Cycle-2 expansion — VI
    L1Signature.VI_VOWEL_HEIGHT_MERGER: "모음 높이 구분",
    # Cycle-3 expansion — ZH / JA
    L1Signature.ZH_ONSET_LARYNGEAL_OVERSHOOT: "어두 평음 강화",
    L1Signature.ZH_VOWEL_HEIGHT_MERGER: "모음 높이 구분",
    L1Signature.JA_CODA_NASAL_OMISSION: "종성 비음 탈락",
    # Cycle-4 expansion — ZH / JA
    L1Signature.ZH_GLIDE_DROP: "이중모음 활음",
    L1Signature.JA_CODA_NASAL_FRONTING: "종성 ㄴ·ㅇ 구분",
    L1Signature.JA_VOWEL_FRONT_MERGER: "ㅡ·ㅜ·ㅣ 구분",
    # Cycle-5 expansion — ZH / JA
    L1Signature.ZH_VOWEL_EU_OMISSION: "ㅡ 탈락",
    L1Signature.ZH_VOWEL_FRONT_MERGER: "ㅡ·ㅜ·ㅣ 구분",
    L1Signature.JA_CODA_NASAL_TO_M: "종성 비음",
    # ja-epenthesis-uu 후속 — JA 종성 폐쇄음 탈락/모음 첨가
    L1Signature.JA_CODA_OBSTRUENT_LOSS: "종성 폐쇄음",
}


# ---------- Phonological processes (14) ----------

PROCESS_LABELS: dict[PhonologicalProcess, str] = {
    PhonologicalProcess.NASALIZATION: "비음화",
    PhonologicalProcess.LATERALIZATION: "유음화",
    PhonologicalProcess.PALATALIZATION: "구개음화",
    PhonologicalProcess.ASPIRATION: "격음화",
    PhonologicalProcess.TENSIFICATION_OBSTRUENT: "경음화",
    PhonologicalProcess.TENSIFICATION_NASAL_STEM: "경음화",
    PhonologicalProcess.TENSIFICATION_SINOKOREAN_L: "경음화",
    PhonologicalProcess.TENSIFICATION_PROSPECTIVE_L: "경음화",
    PhonologicalProcess.TENSIFICATION_COMPOUND: "경음화",
    PhonologicalProcess.H_DELETION: "ㅎ 탈락",
    PhonologicalProcess.RESYLLABIFICATION: "연음",
    PhonologicalProcess.CLUSTER_SIMPLIFICATION: "자음군 단순화",
    PhonologicalProcess.CODA_NEUTRALIZATION: "종성 평음화",
    PhonologicalProcess.N_INSERTION: "ㄴ 첨가",
}


# ---------- Generic Domain fallback ----------

DOMAIN_LABELS: dict[ErrorDomain, str] = {
    ErrorDomain.SEGMENTAL_CONSONANT: "자음 발음",
    ErrorDomain.SEGMENTAL_VOWEL: "모음 발음",
    ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE: "음절 구조",
    ErrorDomain.SUPRASEGMENTAL_PROSODY: "운율",
    ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION: "발음 규칙",
    ErrorDomain.PHONOLOGICAL_RULE_OVERAPPLICATION: "발음 규칙",
}


# ---------- Utterance-level (reading-performance gate / utterance guard) ----

READING_PERF_LABEL = "읽기 오류"
READING_PERF_DEFAULT_CONTENT = "발음이 잘 들리지 않거나 또렷하지 않아요. 한 번 더 또박또박 읽어볼까요?"

# audio_off_script — learner read something very different from the target text.
# FE branches on type=="audio_off_script" to show a re-read prompt.
# See FE: speech-pronunciation-result-detail-dialog.tsx:99-109
AUDIO_OFF_SCRIPT_CONTENT = "녹음 내용이 원문과 크게 달라요. 원문을 소리 내어 읽은 후 다시 시도해 보세요."

# Thresholds for the adapter-side audio_off_script heuristic.
# Applied to char-level edit distance between recognized_text and input_text
# (whitespace stripped on both sides).  Two independent signals; either fires:
#   1. char_edit_rate > OFF_SCRIPT_CHAR_EDIT_RATE_THRESHOLD — mostly different text
#   2. len(recognized_chars) / len(canonical_chars) < OFF_SCRIPT_LENGTH_RATIO_MIN
#      — recognized text is less than 50% the length of the canonical
#
# Rationale:
#   - 0.70 edit-rate threshold: learners with heavy disfluency naturally produce
#     10-30% edits even on correct attempts; 0.70 targets genuine wrong-script
#     cases (completely different 어절, trailing unrelated words, etc.).
#   - 0.50 length ratio: a recognized text shorter than 50% of canonical almost
#     certainly means the learner stopped mid-sentence or spoke something else
#     entirely.  The reading_performance.py gate fires OMISSION_LEXICAL at 0.60,
#     but that gate runs on faster-whisper word-level; the adapter heuristic
#     here runs on K-SAMPA→한글 reconstruction, which may over- or under-count
#     chars; a slightly tighter 0.50 keeps false-positives low.
#
# These constants are exposed so tests can import them directly.
OFF_SCRIPT_CHAR_EDIT_RATE_THRESHOLD: float = 0.70
OFF_SCRIPT_LENGTH_RATIO_MIN: float = 0.50

# Phoneme-level off-script threshold (Issue-2 fix).  Applied to the canonical↔
# realized phoneme-alignment mismatch rate (substitute+delete+insert over
# aligned canonical positions) instead of the K-SAMPA→한글 char edit rate. A
# phoneme mismatch rate above this means the learner read something largely
# different from the target.  Set equal to the char-level off-script threshold
# so the red-card behaviour is unchanged in spirit; the *metric* is now
# phonemic so reconstruction ambiguity (계세요→걔새요) can never trip it.
OFF_SCRIPT_PHONEME_MISMATCH_THRESHOLD: float = 0.70


# ---------- False-positive safety floor (non-skipped path) ----------
#
# Catches the case where ASR (beam+LM) absorbs a large user mismatch into
# canonical and the diagnoser returns errors=[] — wordResults all flip to
# isCorrect=True and FE shows "정확해요" for a blatantly wrong reading.
# When every word in the non-skipped path is marked correct, the adapter
# checks the canonical↔realized phoneme-alignment mismatch rate and forces a
# reading_performance / audio_off_script notice + isCorrect=False on word 0 if
# the mismatch is large enough.
#
# Issue-2 fix (2026-05-20): the floor used to diff the K-SAMPA→한글
# reconstruction (recognized_text) against input_text char-by-char. That
# metric was fooled by ``ksampa_to_hangul`` round-trip ambiguity (e.g. nucleus
# ee/ye/we reconstruct to a different but valid syllable: 계세요→걔새요), so
# perfectly-pronounced utterances tripped the floor and were marked wrong. The
# floor now operates on the phoneme alignment — the same unit the diagnosis
# aligns — so reconstruction noise can never trigger it.
#
# The floor is deliberately looser than the off-script threshold so it only
# fires on clearly suspicious utterances and lets routine ASR noise pass.
# Tunable via env:
#   BAREUN_FP_FLOOR_ENABLED=0               -> disable (legacy behaviour)
#   BAREUN_FP_PHONEME_MISMATCH_FLOOR=<float> -> default 0.50
FALSE_POSITIVE_PHONEME_MISMATCH_FLOOR: float = 0.50


def resolve_type_label(tags) -> str:
    """Pick the most specific user-facing type label for a DiagnosisTags.

    Priority mirrors templates._pick_template: L1 → process → domain.
    Falls back to "발음 오류" if nothing matches (shouldn't happen for a
    surfaced error but keeps the response well-formed).
    """
    if tags.l1_signature is not None and tags.l1_signature in L1_SIGNATURE_LABELS:
        return L1_SIGNATURE_LABELS[tags.l1_signature]
    if (
        tags.phonological_process is not None
        and tags.phonological_process in PROCESS_LABELS
    ):
        return PROCESS_LABELS[tags.phonological_process]
    if tags.error_domain is not None and tags.error_domain in DOMAIN_LABELS:
        return DOMAIN_LABELS[tags.error_domain]
    return "발음 오류"
