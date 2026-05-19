"""Korean feedback message templates + drill word banks.

Templates are keyed by, in priority order:
  1. :class:`L1Signature` — most specific, references both the L1 and the
     phonemic shape, so we can give a targeted hint.
  2. :class:`PhonologicalProcess` — when an L1 signature didn't match but
     the error sits on a Korean phonological rule the learner missed.
  3. :class:`ErrorDomain` × :class:`ErrorForm` — generic fallback.

Slots in templates:
  ``{canonical}`` — canonical phoneme rendered in 한글 자모 (e.g. "ㄹ")
  ``{realized}``  — same, for what the learner produced
  ``{syllable}``  — the Hangul syllable on which the error landed (input text)

Drill banks are indexed the same way; entries are short, concrete word
lists the learner can re-attempt right away. Keep them small (≤5 each)
so the UI doesn't drown the user.
"""

from __future__ import annotations

from typing import Final

from bareun_common.taxonomy import (
    ConfidenceBand,
    ErrorDomain,
    ErrorForm,
    L1Signature,
    PhonologicalProcess,
)

# ---------- K-SAMPA → display 한글 자모 ----------

# Used to render {canonical} / {realized} slots in human-readable form.
# Falls back to the K-SAMPA token verbatim if not in the table — better
# to be obviously technical than to invent a wrong character.
KSAMPA_TO_JAMO: Final[dict[str, str]] = {
    # Onset / coda consonants.
    "k0": "ㄱ", "kk": "ㄲ", "kh": "ㅋ",
    "t0": "ㄷ", "tt": "ㄸ", "th": "ㅌ",
    "p0": "ㅂ", "pp": "ㅃ", "ph": "ㅍ",
    "c0": "ㅈ", "cc": "ㅉ", "ch": "ㅊ",
    "s0": "ㅅ", "ss": "ㅆ", "hh": "ㅎ",
    "nn": "ㄴ", "mm": "ㅁ", "ng": "ㅇ", "ll": "ㄹ",
    # Vowels.
    "aa": "ㅏ", "ee": "ㅔ", "ii": "ㅣ", "oo": "ㅗ",
    "uu": "ㅜ", "vv": "ㅓ", "xx": "ㅡ",
    "ya": "ㅑ", "ye": "ㅖ", "yo": "ㅛ", "yu": "ㅠ", "yv": "ㅕ",
    "wa": "ㅘ", "we": "ㅞ", "wi": "ㅟ", "wv": "ㅝ",
    "xi": "ㅢ",
}  # fmt: skip


def render_phoneme(p: str | None) -> str:
    """Show a phoneme in human-readable form for feedback messages."""
    if p is None:
        return "(없음)"
    return KSAMPA_TO_JAMO.get(p, p)


# ---------- L1 signature messages (highest priority) ----------

L1_MESSAGES: Final[dict[L1Signature, str]] = {
    # ZH
    L1Signature.ZH_LARYNGEAL_3WAY_CONFUSION:
        "한국어는 평음·경음·격음 3중 대립이 있어요. "
        "{syllable}의 [{canonical}] 자리를 [{realized}]가 아닌 [{canonical}]으로 분명히 발음하세요.",
    L1Signature.ZH_CODA_OBSTRUENT_LOSS:
        "한국어 종성 [{canonical}]은 짧고 막히는 소리예요. {syllable}에서 받침을 끝까지 닫아 주세요.",
    L1Signature.ZH_CODA_NASAL_CONFUSION:
        "{syllable}의 종성 [{canonical}]을 [{realized}]로 발음하셨어요. "
        "혀의 위치(앞/뒤)를 다르게 두고 [{canonical}]을 정확히 내세요.",
    L1Signature.ZH_LIQUID_RETROFLEX:
        "한국어 ㄹ은 권설음(中文 r)이 아니에요. "
        "{syllable}에서 혀끝을 윗잇몸에 가볍게 닿게 두고 [{canonical}]로 발음하세요.",
    L1Signature.ZH_VOWEL_EO_O_MERGER:
        "{syllable}의 [ㅓ]를 [ㅗ]로 발음하셨어요. 입술을 둥글리지 말고 평평하게 펴 보세요.",
    L1Signature.ZH_VOWEL_EU_U_MERGER:
        "{syllable}의 [ㅡ]는 입술을 펴고 입을 살짝 옆으로 벌려 발음해요. "
        "[ㅜ]처럼 둥글리지 마세요.",
    # JA
    L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE:
        "한국어는 받침을 그대로 닫고 끝낼 수 있어요. "
        "{syllable} 뒤에 [{realized}] 모음을 덧붙이지 말고 받침으로 끊어 주세요.",
    L1Signature.JA_LARYNGEAL_3WAY_CONFUSION:
        "한국어 평음·경음·격음은 일본어 청·탁 2분과 달라요. "
        "{syllable}의 [{canonical}]을 [{realized}]가 아닌 정확한 슬롯으로 내 보세요.",
    L1Signature.JA_LIQUID_LATERAL:
        "한국어 ㄹ은 일본어 ら행과 위치가 비슷하지만 혀의 움직임이 가벼워요. "
        "{syllable}에서 [{canonical}]을 짧게 한 번 두드리듯 발음하세요.",
    L1Signature.JA_SIBILANT_TENSE_CONFUSION:
        "{syllable}의 [{canonical}]은 [{realized}]보다 더 강하고 긴장된 소리예요. "
        "공기를 세게 내보내 보세요.",
    L1Signature.JA_VOWEL_EO_O_MERGER:
        "{syllable}의 [ㅓ]를 [ㅗ]로 발음하셨어요. 입술을 둥글리지 말고 입을 살짝 더 벌려 주세요.",
    L1Signature.JA_VOWEL_EU_U_MERGER:
        "{syllable}의 [ㅡ]를 [ㅜ]에 가깝게 발음하셨어요. 입술을 둥글리지 마세요.",
    L1Signature.JA_GLIDE_DROP:
        "{syllable}의 [{canonical}]은 활음(j/w)이 들어가는 이중모음이에요. "
        "[{realized}]만 발음하지 말고 활음을 짧게 더해 주세요.",
    # VI
    L1Signature.VI_INITIAL_PLAIN_VOICED:
        "한국어 어두 평음은 무성음이에요. "
        "{syllable}의 [{canonical}]을 베트남어 유성음처럼 울리지 말고 짧게 끊어 주세요.",
    L1Signature.VI_TENSE_CONSONANT_FAILURE:
        "{syllable}의 [{canonical}]은 베트남어에 없는 경음이에요. "
        "후두를 긴장시키고 짧게 터뜨려 보세요.",
    L1Signature.VI_CODA_LIQUID_LOSS:
        "한국어 종성 ㄹ은 베트남어에 없어요. "
        "{syllable}에서 혀끝을 윗잇몸에 닿은 채로 끊어 [{canonical}]로 발음하세요.",
    L1Signature.VI_NORTHERN_R_FRICATIVE:
        "한국어 어두 ㄹ은 마찰음이 아니에요. "
        "{syllable}의 [{canonical}]을 짧게 한 번 두드리듯 발음하세요.",
    L1Signature.VI_CODA_NASAL_MERGER:
        "{syllable}의 받침 [{canonical}] 비음이 사라졌거나 다른 비음으로 바뀌었어요. "
        "끝까지 코로 소리를 빼 주세요. 혀의 위치(앞/뒤)를 바꿔 [{canonical}]을 정확히 내세요.",
    L1Signature.VI_VOWEL_BACK_MERGER:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "한국어 ㅓ·ㅡ·ㅗ는 서로 다른 입 모양이에요.",
    L1Signature.VI_DIPHTHONG_UI_FAILURE:
        "한국어 ㅢ는 [ㅡ] + [ㅣ]를 빠르게 이어 발음해요. "
        "{syllable}에서 [{realized}] 한 모음으로만 내지 마세요.",
    # ===== WS3 ZH expansion =====
    L1Signature.ZH_CODA_NASAL_MERGE_N_NG:
        "{syllable}의 종성 [{canonical}]을 [{realized}]로 발음하셨어요. "
        "ㄴ은 혀끝을 앞 잇몸에 붙이고, ㅇ은 혀 뒤를 입천장에 닿게 두어 분명히 구분해 보세요.",
    L1Signature.ZH_LIQUID_NASAL_CONFUSION:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 내셨어요. "
        "한국어 ㄹ과 ㄴ은 혀의 움직임이 달라요. ㄹ은 혀끝을 한 번 두드리듯 가볍게 발음하세요.",
    L1Signature.ZH_ASPIRATION_DEFICIT:
        "{syllable}의 격음 [{canonical}]은 강한 바람이 함께 나오는 소리예요. "
        "[{realized}]보다 공기를 더 세게 내보내며 발음하세요.",
    L1Signature.ZH_VOWEL_EO_EU_CONFUSION:
        "{syllable}의 [{canonical}]을 [{realized}]로 발음하셨어요. "
        "ㅓ는 입을 더 벌리고, ㅡ는 입술을 평평하게 옆으로 펴서 분명히 구분해 보세요.",
    L1Signature.ZH_FINAL_STOP_RELEASE:
        "한국어 받침 [{canonical}]은 터뜨리지 않고 막은 채로 끝내요. "
        "{syllable}에서 받침 뒤에 [{realized}] 같은 소리를 내지 말고 그대로 끊어 주세요.",

    # ===== WS3 JA expansion =====
    L1Signature.JA_CODA_NASAL_TO_N:
        "{syllable}의 종성 [{canonical}]을 일본어 ん처럼 [{realized}]로 통일해 발음하셨어요. "
        "한국어 ㄴ·ㅁ·ㅇ은 서로 다른 자리로 발음해야 해요.",
    L1Signature.JA_HEAVY_ASPIRATION:
        "{syllable}의 평음 [{canonical}]을 격음처럼 강하게 내셨어요. "
        "공기를 덜 내보내고 짧게 끊어 보세요.",
    L1Signature.JA_TENSE_AS_PLAIN:
        "{syllable}의 경음 [{canonical}]은 후두를 긴장시켜 짧고 단단하게 내는 소리예요. "
        "[{realized}]보다 더 힘 있게 발음해 보세요.",
    L1Signature.JA_VOWEL_WI_MERGER:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 내셨어요. "
        "한국어 ㅟ는 입술을 둥글린 상태에서 [ㅣ]로 자연스럽게 이어 주세요.",
    L1Signature.JA_INITIAL_PLAIN_VOICING:
        "{syllable}의 어두 평음 [{canonical}]은 무성으로 시작해요. "
        "일본어 탁음처럼 울리지 말고 짧고 가볍게 내 주세요.",

    # ===== WS3 VI expansion =====
    L1Signature.VI_CODA_OBSTRUENT_GLOTTAL:
        "{syllable}의 받침 [{canonical}]을 베트남어 성문 폐쇄음처럼 막아 버리셨어요. "
        "한국어 받침은 입 안 같은 자리에서 짧게 막아 마무리해야 분명히 들려요.",
    L1Signature.VI_ASPIRATION_DEFICIT:
        "{syllable}의 격음 [{canonical}]은 강한 바람이 함께 나오는 소리예요. "
        "[{realized}]보다 공기를 더 많이 내보내며 발음해 보세요.",
    L1Signature.VI_DIPHTHONG_SIMPLIFICATION:
        "{syllable}의 [{canonical}]은 두 모음이 빠르게 이어지는 이중모음이에요. "
        "[{realized}] 한 모음으로 줄이지 말고 활음을 짧게 더해 주세요.",
    L1Signature.VI_SIBILANT_FRICATIVE_FAILURE:
        "{syllable}의 [{canonical}]은 마찰이 분명한 소리예요. "
        "[{realized}]처럼 막지 말고 혀끝과 잇몸 사이로 공기를 길게 흘려보내 주세요.",
    L1Signature.VI_VOWEL_QUALITY_LAX:
        "{syllable}의 모음 [{canonical}]이 흐릿하게 들렸어요. "
        "입 모양을 한 번 더 또렷이 잡고 [{canonical}]을 분명히 내세요.",
    L1Signature.VI_ONSET_LARYNGEAL_OVERSHOOT:
        "{syllable}의 [{canonical}] 소리를 더 부드럽게 내 보세요. "
        "경음·격음처럼 강하게 산출되었어요. 후두 긴장을 풀고 공기를 조금만 내보내 주세요.",

    # ===== Cycle-2 expansion: VI =====
    # VI_CODA_NASAL_MERGER에 OMISSION form 추가 — 기존 메시지 키와 다른 문구.
    # L1_MESSAGES는 시그니처 당 하나의 메시지만 가질 수 있으므로
    # 이미 있는 VI_CODA_NASAL_MERGER 메시지를 OMISSION도 커버하도록 보강.
    # 기존 메시지: "{syllable}의 종성 [{canonical}]을 [{realized}]로 발음하셨어요...."
    # 그 메시지에는 {realized} 슬롯이 있는데 OMISSION에는 realized=None이라
    # 렌더러가 "(없음)"을 삽입한다. 별도 메시지가 더 명확하므로 기존 키를 교체.
    # → 대신 OMISSION용 문구를 아래 VI_CODA_NASAL_MERGER_OMISSION 새 키 없이
    #   builder.py에서 form별 분기 처리하는 것이 깔끔하지만, 현 구조에서는
    #   VI_CODA_NASAL_MERGER 단일 키만 허용. 기존 메시지를 OMISSION도 자연스럽게
    #   커버하는 통합 문구로 교체한다.
    L1Signature.VI_VOWEL_HEIGHT_MERGER:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "ㅜ·ㅗ는 입술 모양은 같지만 혀의 높이가 달라요. "
        "ㅔ·ㅣ도 마찬가지예요 — 각 모음을 또렷이 구분해 보세요.",

    # ===== Cycle-3 expansion: ZH / JA =====
    L1Signature.ZH_ONSET_LARYNGEAL_OVERSHOOT:
        "{syllable}의 [{canonical}] 소리가 [{realized}]처럼 더 강하게 산출됐어요. "
        "한국어 평음은 후두 긴장을 덜 주고 공기를 약하게 내보내는 소리예요.",
    L1Signature.ZH_VOWEL_HEIGHT_MERGER:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "ㅜ와 ㅗ는 입술 모양은 같지만 혀의 높이가 달라요 — 또렷이 구분해 보세요.",
    L1Signature.JA_CODA_NASAL_OMISSION:
        "{syllable}의 종성 [{canonical}] 비음이 들리지 않았어요. "
        "받침 비음은 코로 끝까지 소리를 빼주어야 분명히 들려요.",

    # ===== Cycle-4 expansion: ZH / JA =====
    L1Signature.ZH_GLIDE_DROP:
        "{syllable}의 [{canonical}]은 활음(j/w)이 들어가는 이중모음이에요. "
        "[{realized}]만 발음하지 말고 활음을 짧게 더해 주세요.",
    L1Signature.JA_CODA_NASAL_FRONTING:
        "{syllable}의 종성 [ㄴ]을 [ㅇ]에 가깝게 발음하셨어요. "
        "혀끝을 앞 잇몸에 분명히 붙여 [ㄴ]을 정확히 내 주세요.",
    L1Signature.JA_VOWEL_FRONT_MERGER:
        "{syllable}의 [{canonical}]을 [ㅣ]에 가깝게 발음하셨어요. "
        "ㅡ·ㅜ는 [ㅣ]보다 입을 더 좁히고 혀를 뒤로 두는 모음이에요.",

    # ===== Cycle-5 expansion: ZH / JA =====
    L1Signature.ZH_VOWEL_EU_OMISSION:
        "{syllable}의 [ㅡ] 모음이 빠지거나 다른 소리로 바뀌었어요. "
        "[ㅡ]는 입술을 펴고 혀를 뒤로 당긴 상태에서 입을 살짝 벌려 발음해요.",
    L1Signature.ZH_VOWEL_FRONT_MERGER:
        "{syllable}의 [{canonical}]을 [ㅣ]에 가깝게 발음하셨어요. "
        "ㅡ·ㅜ는 [ㅣ]보다 입꼬리가 펴지지 않는 모음이에요. 입을 좌우로 당기지 마세요.",
    L1Signature.JA_CODA_NASAL_TO_M:
        "{syllable}의 종성 [{canonical}]을 [ㅁ]에 가깝게 발음하셨어요. "
        "한국어 ㄴ은 혀끝이, ㅇ은 혀 뒤쪽이 관여하는 소리예요. 입술은 닫지 마세요.",
}


# ---------- Phonological process messages (mid priority) ----------

PROCESS_MESSAGES: Final[dict[PhonologicalProcess, str]] = {
    PhonologicalProcess.NASALIZATION:
        "{syllable}에 비음화가 있어요: 받침 [ㄱ/ㄷ/ㅂ] 뒤 [ㄴ/ㅁ]이 오면 받침을 [ㅇ/ㄴ/ㅁ]으로 발음해요.",
    PhonologicalProcess.LATERALIZATION:
        "{syllable}에서 ㄴ과 ㄹ이 만나면 둘 다 [ㄹ]로 발음해요.",
    PhonologicalProcess.PALATALIZATION:
        "{syllable}의 받침 [ㄷ/ㅌ]이 [ㅣ] 앞에서 [ㅈ/ㅊ]으로 발음돼요.",
    PhonologicalProcess.ASPIRATION:
        "{syllable}에서 받침과 ㅎ이 만나 격음 [ㅋ/ㅌ/ㅍ/ㅊ]으로 합쳐져요.",
    PhonologicalProcess.TENSIFICATION_OBSTRUENT:
        "{syllable}의 받침 [ㄱ/ㄷ/ㅂ] 뒤 자음이 경음 [ㄲ/ㄸ/ㅃ/ㅆ/ㅉ]으로 바뀌어요.",
    PhonologicalProcess.TENSIFICATION_NASAL_STEM:
        "{syllable}에서 용언 어간 받침 [ㄴ/ㅁ] 뒤 어미 자음이 경음으로 바뀌어요.",
    PhonologicalProcess.TENSIFICATION_SINOKOREAN_L:
        "한자어 ㄹ 받침 뒤 [ㄷ/ㅅ/ㅈ]은 경음으로 발음해요. {syllable}이 그 경우예요.",
    PhonologicalProcess.TENSIFICATION_PROSPECTIVE_L:
        "관형사형 -(으)ㄹ 뒤 자음이 경음으로 바뀌어요. {syllable} 뒤에 주의하세요.",
    PhonologicalProcess.TENSIFICATION_COMPOUND:
        "사이시옷이 들어간 합성어예요. {syllable} 뒷자음을 경음으로 발음하세요.",
    PhonologicalProcess.H_DELETION:
        "받침 ㅎ이 모음 앞에서 떨어져요. {syllable}을 ㅎ 없이 발음해 주세요.",
    PhonologicalProcess.RESYLLABIFICATION:
        "받침이 다음 음절 ㅇ과 만나 그쪽으로 넘어가요. {syllable}에서 받침을 끌어 발음하세요.",
    PhonologicalProcess.CLUSTER_SIMPLIFICATION:
        "겹받침 중 한 자음만 발음해요. {syllable}에서 [{canonical}]만 또박또박 내세요.",
    PhonologicalProcess.CODA_NEUTRALIZATION:
        "받침은 [ㄱ/ㄴ/ㄷ/ㄹ/ㅁ/ㅂ/ㅇ] 7개 중 하나로만 발음돼요.",
    PhonologicalProcess.N_INSERTION:
        "{syllable} 사이에 ㄴ이 첨가돼요. 살짝 [ㄴ] 소리를 끼워 주세요.",
}


# ---------- Generic fallbacks ----------

GENERIC_MESSAGES: Final[dict[tuple[ErrorDomain, ErrorForm], str]] = {
    # SEGMENTAL_CONSONANT
    (ErrorDomain.SEGMENTAL_CONSONANT, ErrorForm.SUBSTITUTION):
        "{syllable}의 [{canonical}]을 [{realized}]로 발음하셨어요. 정확한 자음을 다시 시도해 보세요.",
    (ErrorDomain.SEGMENTAL_CONSONANT, ErrorForm.OMISSION):
        "{syllable}의 받침 [{canonical}]을 발음하지 않으셨어요. 받침을 끝까지 내 주세요.",
    (ErrorDomain.SEGMENTAL_CONSONANT, ErrorForm.INSERTION):
        "{syllable} 부근에 [{realized}] 자음이 더 들어갔어요. 표기에 있는 소리만 정확히 내 주세요.",
    (ErrorDomain.SEGMENTAL_CONSONANT, ErrorForm.DISTORTION):
        "{syllable}의 [{canonical}] 소리가 흐릿하거나 다르게 들렸어요. "
        "입 모양과 혀 위치를 다시 확인해 보세요.",
    # SEGMENTAL_VOWEL
    (ErrorDomain.SEGMENTAL_VOWEL, ErrorForm.SUBSTITUTION):
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. 입 모양을 확인해 보세요.",
    (ErrorDomain.SEGMENTAL_VOWEL, ErrorForm.OMISSION):
        "{syllable}의 모음 [{canonical}]이 분명히 들리지 않았어요. 입을 더 또렷이 벌려 발음해 보세요.",
    (ErrorDomain.SEGMENTAL_VOWEL, ErrorForm.INSERTION):
        "{syllable} 뒤에 [{realized}] 모음이 더 들어갔어요. 받침을 그대로 닫고 끝내 주세요.",
    (ErrorDomain.SEGMENTAL_VOWEL, ErrorForm.DISTORTION):
        "{syllable}의 [{canonical}] 모음이 흐릿하거나 다르게 들렸어요. 입 모양을 또렷이 잡아 보세요.",
    # SUPRASEGMENTAL_SYLLABLE_STRUCTURE
    (ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE, ErrorForm.SUBSTITUTION):
        "{syllable}의 음절 구조가 다르게 들렸어요. 받침과 모음을 또렷이 구분해 발음해 보세요.",
    (ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE, ErrorForm.OMISSION):
        "{syllable}의 일부 소리가 빠졌어요. 음절을 끝까지 발음해 주세요.",
    (ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE, ErrorForm.INSERTION):
        "{syllable} 옆에 [{realized}] 소리가 더 들어갔어요. 받침을 그대로 닫고 끝내 주세요.",
    (ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE, ErrorForm.DISTORTION):
        "{syllable}의 발음이 흐릿하게 들렸어요. 음절을 또렷이 끊어 발음해 주세요.",
    # SUPRASEGMENTAL_PROSODY
    (ErrorDomain.SUPRASEGMENTAL_PROSODY, ErrorForm.SUBSTITUTION):
        "{syllable}의 억양이나 길이가 자연스럽지 않았어요. 한국어 리듬에 맞춰 다시 시도해 보세요.",
    (ErrorDomain.SUPRASEGMENTAL_PROSODY, ErrorForm.DISTORTION):
        "{syllable}의 운율이 흐릿하게 들렸어요. 한국어의 자연스러운 강세와 길이를 살려 보세요.",
    # PHONOLOGICAL_RULE_NONAPPLICATION
    (ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION, ErrorForm.SUBSTITUTION):
        "{syllable}에 적용되어야 할 발음 규칙이 빠졌어요.",
    (ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION, ErrorForm.OMISSION):
        "{syllable}에 적용되어야 할 발음 규칙이 빠졌어요.",
    (ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION, ErrorForm.INSERTION):
        "{syllable}에 적용되어야 할 발음 규칙이 빠지고 다른 소리가 끼어들었어요.",
    (ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION, ErrorForm.DISTORTION):
        "{syllable}에 적용되어야 할 발음 규칙이 약하게 들렸어요.",
    # PHONOLOGICAL_RULE_OVERAPPLICATION
    (ErrorDomain.PHONOLOGICAL_RULE_OVERAPPLICATION, ErrorForm.SUBSTITUTION):
        "{syllable}에 발음 규칙이 잘못 적용됐어요. 표기 그대로 발음하는 게 맞아요.",
    (ErrorDomain.PHONOLOGICAL_RULE_OVERAPPLICATION, ErrorForm.OMISSION):
        "{syllable}에 불필요한 발음 규칙이 적용되어 한 소리가 빠졌어요. 표기 그대로 발음해 보세요.",
    (ErrorDomain.PHONOLOGICAL_RULE_OVERAPPLICATION, ErrorForm.INSERTION):
        "{syllable}에 불필요한 소리가 더해졌어요. 표기 그대로 발음해 보세요.",
    (ErrorDomain.PHONOLOGICAL_RULE_OVERAPPLICATION, ErrorForm.DISTORTION):
        "{syllable}에 발음 규칙이 불필요하게 적용되어 흐릿하게 들렸어요.",
}


# ---------- Track-W: low-confidence (foreignness signal) messages ----------
#
# When an equal-op canonical phoneme has a notably low ASR posterior, the
# learner produced something close enough to canonical that no substitution
# fired, but the model is "less sure" the realization sounded fully native.
# Track-U's analysis (AI/docs/demo-flow-validation-2026-05-19.md) showed this
# pattern is a robust foreign-accent signal: B-class native gap ~0.43,
# C-class ~0.54. K-SAMPA can't pin a specific foreign articulation, so we
# stay deliberately gentle — guide the learner to compare with the reference
# rather than naming a wrong sound.
#
# Wording principles (per user policy 2026-05-19):
#   - No internal jargon ("K-SAMPA", "posterior") — learners hear nothing
#     useful in numbers, only in actions.
#   - No negative labels ("foreign-sounding", "외국인스럽다") — the goal is
#     to keep the learner trying, not to flag them as Other.
#   - Constructive: every message names a concrete next action (listen
#     again, repeat, focus on a specific syllable).
#   - LOW band invites comparison; VERY_LOW band invites a fresh attempt.

# Default copy when no L1 signature attached. {syllable} is the input
# character at the diagnosed position.
LOW_CONFIDENCE_MESSAGES: Final[dict[ConfidenceBand, str]] = {
    ConfidenceBand.LOW:
        "{syllable}의 발음이 표준 발음과 살짝 다르게 들렸어요. "
        "가이드 발음을 한 번 더 들어 보고 입 모양을 따라 해 보세요.",
    ConfidenceBand.VERY_LOW:
        "{syllable}의 발음이 표준 발음과 다르게 들렸어요. "
        "가이드 발음을 천천히 들어 본 다음 다시 한번 발음해 보세요.",
}


# Optional L1-aware overlay for LOW_CONFIDENCE_ARTICULATION — when an L1 is
# known we can keep the same wording but add a gentle "이 자리는 한국어 화자
# 발음과 입 모양이 살짝 달라요" framing. Empty for now; can be filled per L1
# without breaking the default path.
LOW_CONFIDENCE_L1_MESSAGES: Final[dict[tuple[str, ConfidenceBand], str]] = {}


# ---------- Drill banks ----------

# Short word lists per signature/process. Kept small + concrete; the UI
# can mix these with the learner's own utterance for re-take prompts.
DRILL_BANK: Final[dict[L1Signature | PhonologicalProcess, list[str]]] = {
    # L1 signatures (original).
    L1Signature.VI_CODA_LIQUID_LOSS: ["달", "물", "겨울", "하늘", "별"],
    L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE: ["책", "밥", "컵", "한국", "맛"],
    L1Signature.ZH_LARYNGEAL_3WAY_CONFUSION: ["가구·카구·까구", "달다·딸다·탈다"],
    L1Signature.JA_LARYNGEAL_3WAY_CONFUSION: ["가구·카구·까구", "달다·딸다·탈다"],
    L1Signature.VI_TENSE_CONSONANT_FAILURE: ["빵", "꿀", "딸기", "쌀", "찌개"],
    L1Signature.JA_SIBILANT_TENSE_CONFUSION: ["사다·싸다", "쓰다·스다"],
    L1Signature.ZH_VOWEL_EO_O_MERGER: ["어머니·오모니", "거기·고기"],
    L1Signature.JA_VOWEL_EO_O_MERGER: ["어머니·오모니", "거기·고기"],
    L1Signature.ZH_VOWEL_EU_U_MERGER: ["그림·구림", "음식·움식"],
    L1Signature.JA_VOWEL_EU_U_MERGER: ["그림·구림", "음식·움식"],
    L1Signature.JA_GLIDE_DROP: ["야구", "여자", "요리", "유리"],
    L1Signature.VI_DIPHTHONG_UI_FAILURE: ["의사", "회의", "민주주의"],
    L1Signature.VI_VOWEL_BACK_MERGER: ["거리·구리·고리", "어머·오모", "가다·고다", "사다·소다"],
    L1Signature.VI_CODA_NASAL_MERGER: ["산·상", "감·강", "한국·항국"],
    L1Signature.ZH_CODA_NASAL_CONFUSION: ["산·상", "감·강", "한국·항국"],
    L1Signature.ZH_CODA_OBSTRUENT_LOSS: ["밥", "책", "옷", "꽃"],
    L1Signature.ZH_LIQUID_RETROFLEX: ["라디오", "사람", "달"],
    L1Signature.JA_LIQUID_LATERAL: ["라디오", "사람", "달"],
    L1Signature.VI_INITIAL_PLAIN_VOICED: ["가다", "다리", "바다", "지구"],
    L1Signature.VI_NORTHERN_R_FRICATIVE: ["라디오", "리본", "로마", "노래"],
    # WS3 expansion — ZH.
    L1Signature.ZH_CODA_NASAL_MERGE_N_NG: ["반·방", "신·싱", "한·항", "전·정"],
    L1Signature.ZH_LIQUID_NASAL_CONFUSION: ["나라·라라", "노래·로래", "물·문"],
    L1Signature.ZH_ASPIRATION_DEFICIT: ["칼·갈", "타다·다다", "파다·바다"],
    L1Signature.ZH_VOWEL_EO_EU_CONFUSION: ["어른·으른", "거기·그기", "버스·브스"],
    L1Signature.ZH_FINAL_STOP_RELEASE: ["밥·바브", "책·채그", "옷·오스"],
    # WS3 expansion — JA.
    L1Signature.JA_CODA_NASAL_TO_N: ["감·간·강", "참·찬·창", "범·번·벙"],
    L1Signature.JA_HEAVY_ASPIRATION: ["가다·카다", "다리·타리", "비다·피다"],
    L1Signature.JA_TENSE_AS_PLAIN: ["깨다·개다", "또박·도박", "빨래·발래"],
    L1Signature.JA_VOWEL_WI_MERGER: ["위·이", "쉬다·시다", "취미·치미"],
    L1Signature.JA_INITIAL_PLAIN_VOICING: ["고기·꼬기", "다리·따리", "비·삐"],
    # WS3 expansion — VI.
    L1Signature.VI_CODA_OBSTRUENT_GLOTTAL: ["밥", "책", "옷", "박", "맛"],
    L1Signature.VI_ASPIRATION_DEFICIT: ["코·고", "타다·다다", "파도·바도"],
    L1Signature.VI_DIPHTHONG_SIMPLIFICATION: ["요리·오리", "야구·아구", "위·이"],
    L1Signature.VI_SIBILANT_FRICATIVE_FAILURE: ["사람·다람", "수업·두업", "시간·디간"],
    L1Signature.VI_VOWEL_QUALITY_LAX: ["가·아", "기·이", "구·우"],
    L1Signature.VI_ONSET_LARYNGEAL_OVERSHOOT: ["가구·까구·카구", "다리·따리·타리", "비다·삐다·피다", "사다·싸다"],
    # Cycle-2 expansion — VI.
    L1Signature.VI_VOWEL_HEIGHT_MERGER: ["오리·우리", "고기·구기", "네·니", "세상·시상", "모음·무음"],
    # Cycle-3 expansion — ZH / JA.
    L1Signature.ZH_ONSET_LARYNGEAL_OVERSHOOT: ["가구·까구·카구", "다리·따리·타리", "비다·삐다·피다", "사다·싸다"],
    L1Signature.ZH_VOWEL_HEIGHT_MERGER: ["오리·우리", "고기·구기", "구두·고두", "수박·소박"],
    L1Signature.JA_CODA_NASAL_OMISSION: ["산", "강", "감", "한국", "공원"],
    # Cycle-4 expansion — ZH / JA.
    L1Signature.ZH_GLIDE_DROP: ["야구·아구", "여자·어자", "요리·오리", "유리·우리", "과자·가자"],
    L1Signature.JA_CODA_NASAL_FRONTING: ["산·상", "반·방", "한·항", "전·정"],
    L1Signature.JA_VOWEL_FRONT_MERGER: ["그림·기림", "음식·임식", "구두·기두", "수업·시업"],
    # Cycle-5 expansion — ZH / JA.
    L1Signature.ZH_VOWEL_EU_OMISSION: ["그림·기림", "음식·임식", "으른·이른", "스스로·시시로"],
    L1Signature.ZH_VOWEL_FRONT_MERGER: ["구두·기두", "수업·시업", "우리·이리"],
    L1Signature.JA_CODA_NASAL_TO_M: ["산·삼", "한·함", "강·감", "전·점"],
    # Phonological processes (when no L1 signature fired).
    PhonologicalProcess.NASALIZATION: ["국물", "받는다", "악마", "십만"],
    PhonologicalProcess.LATERALIZATION: ["신라", "칼날", "권력"],
    PhonologicalProcess.PALATALIZATION: ["굳이", "같이", "해돋이"],
    PhonologicalProcess.ASPIRATION: ["좋고", "놓다", "낙하"],
    PhonologicalProcess.TENSIFICATION_OBSTRUENT: ["학교", "국밥", "옷고름"],
    PhonologicalProcess.TENSIFICATION_NASAL_STEM: ["신다·신따", "안고·안꼬", "감다·감따"],
    PhonologicalProcess.TENSIFICATION_SINOKOREAN_L: ["갈등", "발달", "일자리"],
    PhonologicalProcess.TENSIFICATION_PROSPECTIVE_L: ["할 것", "갈 곳", "올 사람"],
    PhonologicalProcess.TENSIFICATION_COMPOUND: ["콧등", "촛불", "햇살"],
    PhonologicalProcess.H_DELETION: ["좋아", "놓아", "낳은"],
    PhonologicalProcess.RESYLLABIFICATION: ["옷이", "꽃이", "값이"],
    PhonologicalProcess.CLUSTER_SIMPLIFICATION: ["넓다", "값", "닭"],
    PhonologicalProcess.CODA_NEUTRALIZATION: ["옷", "잎", "꽃", "밭"],
    PhonologicalProcess.N_INSERTION: ["솜이불", "한여름", "꽃잎"],
}


# ---------- Phoneme pair drill bank ----------

# (canonical, realized) → example words. Used when build_feedback wants a
# drill keyed not by L1 signature but by the raw phoneme contrast that
# fired (low-confidence diagnoses where no signature matched but we still
# know what was swapped). Keep small + concrete; UI mixes with learner's
# own utterance for re-take prompts.
PAIR_DRILL_BANK: Final[dict[tuple[str, str], list[str]]] = {
    # === Vowel monophthong contrasts ===
    ("vv", "oo"): ["어머니·오모니", "거기·고기", "버스·보스"],     # ㅓ↔ㅗ
    ("oo", "vv"): ["오리·어리", "고기·거기"],
    ("xx", "uu"): ["그림·구림", "음식·움식", "버스·부스"],         # ㅡ↔ㅜ
    ("uu", "xx"): ["구두·그두", "수업·스업"],
    ("vv", "xx"): ["어른·으른", "거리·그리", "거기·그기"],         # ㅓ↔ㅡ
    ("xx", "vv"): ["그림·거림", "음식·엄식"],
    ("aa", "ee"): ["아침·에침", "사람·세람"],                      # ㅏ↔ㅔ
    ("ee", "aa"): ["네·나", "세상·사상"],
    ("oo", "uu"): ["오리·우리", "고기·구기"],                      # ㅗ↔ㅜ
    ("uu", "oo"): ["구두·고두", "수박·소박"],
    ("ee", "ii"): ["네·니", "세상·시상", "게·기", "베개·비개"],   # ㅔ↔ㅣ
    ("ii", "ee"): ["이·에", "기다·게다", "비·베"],
    # === Diphthong ↔ monophthong drops ===
    ("ya", "aa"): ["야구·아구", "야자·아자", "양산·앙산"],
    ("yv", "vv"): ["여자·어자", "여행·어행", "연필·언필"],
    ("yo", "oo"): ["요리·오리", "교실·고실", "효과·호과"],
    ("yu", "uu"): ["유리·우리", "유명·우명"],
    ("wa", "aa"): ["과자·가자", "화학·하학"],
    ("wi", "ii"): ["위·이", "쉬다·시다"],
    ("xi", "ii"): ["의사·이사", "회의·회이", "민주주의·민주주이"],
    ("xi", "uu"): ["의자·우자"],
    # === Laryngeal 3-way (plain / tense / aspirated) ===
    ("k0", "kh"): ["가구·카구", "감·캄", "거기·커기"],
    ("kh", "k0"): ["코·고", "칼·갈", "캠프·갬프"],
    ("k0", "kk"): ["가구·까구", "거기·꺼기", "감자·깜자"],
    ("kk", "k0"): ["깜빡·감박", "꼭·곡"],
    ("t0", "th"): ["다리·타리", "도장·토장"],
    ("th", "t0"): ["타다·다다", "토끼·도끼"],
    ("t0", "tt"): ["다리·따리", "달·딸"],
    ("tt", "t0"): ["딸기·달기", "또·도"],
    ("p0", "ph"): ["바다·파다", "비·피"],
    ("ph", "p0"): ["파도·바도", "포도·보도"],
    ("p0", "pp"): ["빵·방", "비·삐"],
    ("pp", "p0"): ["빨래·발래", "뽑다·봅다"],
    ("c0", "ch"): ["자다·차다", "지구·치구"],
    ("ch", "c0"): ["참외·잠외", "초·조"],
    ("c0", "cc"): ["자다·짜다", "지구·찌구"],
    ("cc", "c0"): ["짜다·자다", "찌개·지개"],
    # === Sibilant tense ===
    ("ss", "s0"): ["사다·싸다", "쓰다·스다", "쌀·살"],
    ("s0", "ss"): ["사다·싸다", "수업·쑤업"],
    # === Nasal coda confusions ===
    ("nn", "ng"): ["산·상", "반·방", "한·항", "전·정"],
    ("ng", "nn"): ["상·산", "강·간", "공·곤"],
    ("nn", "mm"): ["산·삼", "한·함"],
    ("mm", "nn"): ["감·간", "참·찬"],
    ("mm", "ng"): ["감·강", "범·벙"],
    ("ng", "mm"): ["강·감", "공·곰"],
    # === Liquid / nasal ===
    ("ll", "nn"): ["나라·라라", "사람·사남", "달·단"],
    ("nn", "ll"): ["나라·라라", "노래·로래"],
    # === Coda obstruent loss / glottal stop ===
    ("k0", None): ["책", "박", "악"],
    ("t0", None): ["밭", "옷"],
    ("p0", None): ["밥", "컵"],
    # === Vowel + glide ===
    ("wv", "vv"): ["권력·건력", "원·언"],
    ("we", "ee"): ["회의·헤의", "외국·에국"],
}


__all__ = [
    "DRILL_BANK",
    "GENERIC_MESSAGES",
    "KSAMPA_TO_JAMO",
    "L1_MESSAGES",
    "LOW_CONFIDENCE_L1_MESSAGES",
    "LOW_CONFIDENCE_MESSAGES",
    "PAIR_DRILL_BANK",
    "PROCESS_MESSAGES",
    "render_phoneme",
]
