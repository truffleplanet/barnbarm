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

Track-Z 2026-05-19 — motor instruction wording
-----------------------------------------------
"이전보다 구체적인 안내" 목표로 모든 메시지에 **입 모양 · 혀 위치 · 호기 · 행동
유도** 중 하나 이상을 명시적으로 포함하도록 확장. 음향 진단(formant, VOT 등)
없이 가능한 범위에서 enum-rule + L1 deterministic 매핑.

톤 가이드 (FE/bareunbaleum/features/articulation/data/phoneme-guides.ts 패턴):
- 한국어 2 문장 이내 (진단 + 행동 유도).
- 첫 문장 = 진단/비교 ("ㄹ 받침이 약하게 들렸어요").
- 두 번째 문장 = 행동 유도 ("혀끝을 윗니 뒤 잇몸에 대고 떼지 않은 채 멈춰
  보세요").
- 음향 단서 (VOT, F0, formant) 노출 X — 학습자가 행동으로 따라할 수 있는
  '입 모양 / 혀 위치 / 호기' 만 명시.
- 부정 / 모욕적 wording 금지.
- "권설음, 측음, 무성무기음" 같은 전문 용어는 학습자가 듣기엔 추상적이라
  되도록 회피 — "혀를 말지 마세요", "혀끝을 가볍게 한 번 두드리세요" 같은
  손가락으로 짚을 수 있는 표현으로 풀어쓴다.

한계 (AI/docs/motor-instruction-wording-2026-05-19.md):
- 음향 feature 없음 → 학습자 specific "당신이 입을 덜 벌렸어요" 진단 불가능.
  docs/음운변화, 조음장애 유형 정의.md 의 일반 motor instruction 만 채택.
- L1 × enum 매트릭스 다 채우지 않음 — 빈도 높은 패턴부터.
- 음성학자 검수 + 학습자 dogfood 가 가치 검증 — Phase 2 formant 분석 후속.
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
    # ===== ZH base =====
    # Track-Z: 평음·경음·격음 3원 대립 — 입 모양은 같고 입김(호기) 양과 후두
    # 긴장도가 다르다. ZH 학습자는 만다린 유기/무기 2원 대립만 있어 한국어
    # 평음을 격음 또는 유성음으로 산출. 손바닥을 입 앞에 대고 입김 양으로 확인
    # 하는 cue 가 가장 잘 통한다 (phoneme-guides.ts ZH_LARYNGEAL_3WAY).
    L1Signature.ZH_LARYNGEAL_3WAY_CONFUSION:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "평음은 입김을 약하게, 격음은 손바닥에 바람이 닿을 만큼 세게, "
        "경음은 목을 잠그고 짧고 단단하게 — 세 소리의 입김 양으로 구분해 보세요.",
    # Track-Z: 종성 폐쇄음 — 만다린에는 받침 [k̚ t̚ p̚]이 없어 모음 첨가 또는
    # 탈락. 받침은 '소리를 내는' 게 아니라 '입 모양을 만들고 멈추는' 것.
    # phoneme-guides.ts ZH_CODA_OBSTRUENT_LOSS, ZH_FINAL_STOP_RELEASE 톤.
    L1Signature.ZH_CODA_OBSTRUENT_LOSS:
        "{syllable}의 받침 [{canonical}]이 잘 들리지 않았어요. "
        "받침은 소리를 내는 게 아니라 입 모양을 만들고 멈추는 거예요 — "
        "ㄱ받침은 혓뿌리를 입천장 안쪽에, ㄷ받침은 혀끝을 윗니 뒤에, ㅂ받침은 두 입술을 붙여 멈춰 보세요.",
    # Track-Z: 받침 비음 ㄴ/ㅁ/ㅇ — 막히는 위치(입술/혀끝/혀뿌리)가 핵심.
    # 거울 보며 입 모양 확인하는 cue.
    L1Signature.ZH_CODA_NASAL_CONFUSION:
        "{syllable}의 종성 [{canonical}]을 [{realized}]로 발음하셨어요. "
        "받침 ㄴ은 혀끝을 윗니 뒤 잇몸에, ㅁ은 두 입술을 다물고, "
        "ㅇ은 혀뿌리를 입천장 뒤쪽에 댄 채로 콧길로 소리를 내 보세요.",
    # Track-Z: ㄹ 권설 — 혀를 안쪽으로 말지 않는 게 핵심 행동.
    # phoneme-guides.ts ZH_LIQUID_RETROFLEX 톤 그대로.
    L1Signature.ZH_LIQUID_RETROFLEX:
        "{syllable}의 [{canonical}]이 중국어 'r'처럼 들렸어요. "
        "혀를 안쪽으로 말지 말고, 혀끝을 윗니 바로 뒤 잇몸에 가볍게 한 번 톡 치고 떼어 보세요.",
    # Track-Z: ㅓ/ㅗ — 입술 모양 차이가 결정적. 거울 cue.
    L1Signature.ZH_VOWEL_EO_O_MERGER:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "ㅓ는 입술을 평평하게 펴고, ㅗ는 입술을 동그랗게 모으세요 — 거울 보고 입꼬리 모양을 확인해 보세요.",
    # Track-Z: ㅡ/ㅜ — 입술 모양만 다름 (혀 높이는 같음). "미소짓는 입 vs 휘파람 입".
    L1Signature.ZH_VOWEL_EU_U_MERGER:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "ㅡ는 미소짓듯 입술을 옆으로 펴고, ㅜ는 휘파람 불듯 입술을 앞으로 모아 보세요.",

    # ===== JA base =====
    # Track-Z: JA 시그니처 1위 — 종성 후 모음 첨가. 받침에서 입을 닫은 채로
    # 멈추는 행동이 핵심. phoneme-guides.ts JA_VOWEL_EPENTHESIS 톤.
    L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE:
        "{syllable}의 받침 뒤에 [{realized}] 소리가 더 따라 나왔어요. "
        "받침에서 입 모양을 만든 채로 1초 멈춰 보세요 — 다음 음절로 넘기지 않고 그대로 끊으면 됩니다.",
    # Track-Z: JA 평·경·격 — 호기 양으로 구분.
    L1Signature.JA_LARYNGEAL_3WAY_CONFUSION:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 내셨어요. "
        "한국어 평음·경음·격음은 입 모양은 같고 입김 양이 달라요 — "
        "손바닥을 입 앞에 대고 '가-까-카'를 발음하며 바람 세기를 비교해 보세요.",
    # Track-Z: JA ㄹ — 어두는 톡(탄설음), 종성은 댄 채로 멈춤(설측음).
    # 한 시그니처에 두 위치 모두 안내 — phoneme-guides.ts JA_LIQUID_LATERAL.
    L1Signature.JA_LIQUID_LATERAL:
        "{syllable}의 [{canonical}]이 약하게 들렸어요. "
        "어두 ㄹ은 혀끝으로 윗니 뒤 잇몸을 한 번 톡 치고 떼고, 받침 ㄹ은 같은 자리에 댄 채로 멈춰 보세요.",
    # Track-Z: ㅅ vs ㅆ — 혀끝 긴장도.
    L1Signature.JA_SIBILANT_TENSE_CONFUSION:
        "{syllable}의 [{canonical}]이 [{realized}]보다 약하게 들렸어요. "
        "ㅆ은 입꼬리에 힘을 주어 공기 통로를 좁히고, 짧게 '쉿'하는 느낌으로 더 날카롭게 내 보세요.",
    # Track-Z: ㅓ/ㅗ — JA 시그니처 2위. 입술 동그라미 여부.
    L1Signature.JA_VOWEL_EO_O_MERGER:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "ㅓ는 입꼬리를 양옆으로 살짝 당겨 평평하게, ㅗ는 입술을 동그랗게 모으세요.",
    # Track-Z: ㅡ/ㅜ — JA 'う' 영향 분리.
    L1Signature.JA_VOWEL_EU_U_MERGER:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "ㅡ는 미소짓듯 입술을 옆으로 펴고, ㅜ는 휘파람 불듯 앞으로 모아 보세요.",
    # Track-Z: 활음 — 앞 'ㅣ' 입 모양으로 시작해 본모음 입 모양으로 미끄러짐.
    L1Signature.JA_GLIDE_DROP:
        "{syllable}의 [{canonical}]에서 앞부분 활음이 잘 들리지 않았어요. "
        "처음에 'ㅣ' 입 모양으로 짧게 시작해서 [{realized}] 입 모양으로 미끄러지듯 이어 발음해 보세요.",

    # ===== VI base =====
    # Track-Z: VI 어두 평음 유성화. 베트남어 'b/d/g' 처럼 성대가 미리 떨리지
    # 않게 — 한숨 쉬듯 가볍게 시작. phoneme-guides.ts VI_INITIAL_PLAIN_VOICED.
    L1Signature.VI_INITIAL_PLAIN_VOICED:
        "{syllable}의 어두 [{canonical}]이 베트남어 유성음처럼 미리 울렸어요. "
        "목에 손을 대도 첫소리에서 떨림이 거의 안 느껴질 만큼 가볍게 — 한숨 쉬듯 부드럽게 시작해 보세요.",
    # Track-Z: VI 경음 — 후두 긴장 + 짧고 단단한 터짐. 손바닥에 바람이 거의
    # 안 느껴지면서 분명한 소리. phoneme-guides.ts VI_TENSE_CONSONANT_FAILURE.
    L1Signature.VI_TENSE_CONSONANT_FAILURE:
        "{syllable}의 경음 [{canonical}]이 평음에 가깝게 약하게 들렸어요. "
        "목에 힘을 살짝 주고, 입김을 거의 내보내지 않은 채 짧고 단단하게 터뜨려 보세요.",
    # Track-Z: VI 시그니처 1위 — 받침 ㄹ. 혀끝을 댄 채 멈춤이 핵심.
    L1Signature.VI_CODA_LIQUID_LOSS:
        "{syllable}의 받침 [{canonical}]이 약하게 들렸어요. "
        "혀끝을 윗니 바로 뒤 잇몸에 댄 다음 떼지 않고 1초 멈춰 보세요 — 받침 ㄹ은 톡 치지 않고 댄 채로 끝납니다.",
    # Track-Z: VI 북부 어두 ㄹ — 마찰음 아닌 가벼운 두드림.
    L1Signature.VI_NORTHERN_R_FRICATIVE:
        "{syllable}의 어두 [{canonical}]이 [{realized}] 같은 마찰음으로 들렸어요. "
        "공기를 흘려보내지 말고, 혀끝으로 윗니 뒤 잇몸을 가볍게 한 번 톡 치고 떼어 보세요.",
    # Track-Z: VI 받침 비음 — 위치(앞/뒤) + 끝까지 코로.
    L1Signature.VI_CODA_NASAL_MERGER:
        "{syllable}의 받침 [{canonical}]이 약하게 들리거나 다른 비음에 가깝게 들렸어요. "
        "ㄴ은 혀끝을 윗니 뒤, ㅁ은 두 입술을 다물고, ㅇ은 혀뿌리를 입천장 뒤쪽에 댄 채로 코로 끝까지 소리를 내 보세요.",
    # Track-Z: VI 후설 모음 군집 — ㅏ/ㅓ/ㅗ/ㅡ 네 모음 모두 입 벌림과 입술
    # 모양으로 구분. phoneme-guides.ts VI_VOWEL_BACK_MERGER 톤.
    L1Signature.VI_VOWEL_BACK_MERGER:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "ㅏ는 입을 크게, ㅓ는 입을 중간으로 벌리고 입술 평평, ㅗ는 입술을 동그랗게, ㅡ는 입을 거의 닫고 평평하게 — 네 모음 입 모양을 거울로 확인해 보세요.",
    # Track-Z: ㅢ — 두 모음 연결. ㅡ 입 모양 시작 → ㅣ 입 모양 도착.
    L1Signature.VI_DIPHTHONG_UI_FAILURE:
        "{syllable}의 [{canonical}]이 한 모음에 가깝게 들렸어요. "
        "처음에 ㅡ 입 모양(평평하게)으로 시작해 ㅣ 입 모양(살짝 미소)으로 빠르게 이어 한 음절로 들리게 발음해 보세요.",
    # ===== WS3 ZH expansion =====
    # Track-Z: 받침 ㄴ vs ㅇ — 혀끝(앞)과 혀뿌리(뒤) 두 위치만으로 충분.
    L1Signature.ZH_CODA_NASAL_MERGE_N_NG:
        "{syllable}의 종성 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "ㄴ은 혀끝을 윗니 바로 뒤 잇몸에 분명히 붙이고, ㅇ은 혀끝은 떼고 혀뿌리를 입천장 뒤쪽에 댄 채로 코로 소리를 내 보세요.",
    # Track-Z: ㄹ↔ㄴ — 혀의 움직임 차이 (가벼운 두드림 vs 댄 채 멈춤).
    L1Signature.ZH_LIQUID_NASAL_CONFUSION:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "ㄹ은 혀끝으로 윗니 뒤 잇몸을 가볍게 한 번 톡 치고 떼고, ㄴ은 같은 자리에 댄 채로 멈추세요 — 두 소리의 혀 움직임이 다릅니다.",
    # Track-Z: 격음 호기 부족 — 손바닥 cue.
    L1Signature.ZH_ASPIRATION_DEFICIT:
        "{syllable}의 격음 [{canonical}]이 평음처럼 약하게 들렸어요. "
        "손바닥을 입 앞에 대고, 격음을 떼는 순간 강한 입김이 손바닥에 닿도록 'ㅎ'을 함께 터뜨리듯 발음해 보세요.",
    # Track-Z: ㅓ vs ㅡ — 턱 벌림 차이가 결정적 (입술은 둘 다 평평).
    L1Signature.ZH_VOWEL_EO_EU_CONFUSION:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "ㅓ는 입을 살짝 벌리고 혀를 중간 높이로, ㅡ는 입을 거의 닫고 혀를 입천장에 가깝게 올려 보세요 — 둘 다 입술은 평평합니다.",
    # Track-Z: 받침 + 모음 첨가 (ZH 파생 — 모음 다양성).
    L1Signature.ZH_FINAL_STOP_RELEASE:
        "{syllable}의 받침 뒤에 [{realized}] 같은 소리가 새어 나왔어요. "
        "받침에서 입 모양을 만들고 입술이나 혀를 그대로 1초 붙여둔 채 멈춰 보세요 — 떼는 순간 소리가 새지 않게 합니다.",

    # ===== WS3 JA expansion =====
    # Track-Z: 'ん'에 모두 통일됨 — 세 위치 구분이 핵심.
    L1Signature.JA_CODA_NASAL_TO_N:
        "{syllable}의 종성 [{canonical}]이 일본어 ん처럼 [{realized}]에 가깝게 발음됐어요. "
        "한국어 받침 비음은 입술(ㅁ)·혀끝(ㄴ)·혀뿌리(ㅇ) 세 위치가 분명히 달라요 — 거울 보며 마지막 입 모양을 확인해 보세요.",
    # Track-Z: JA 격음 과잉 — 손바닥에 짧고 분명한 한 번의 바람만.
    # phoneme-guides.ts JA_HEAVY_ASPIRATION 톤.
    L1Signature.JA_HEAVY_ASPIRATION:
        "{syllable}의 평음 [{canonical}]을 격음처럼 강하게 내셨어요. "
        "어깨와 목에 힘을 빼고, 손바닥에 입김이 거의 안 느껴질 만큼 가볍게 — 한숨 쉬듯 부드럽게 시작해 보세요.",
    # Track-Z: 경음 → 평음 (JA 시그니처). 후두 긴장 + 짧고 단단한 터짐.
    L1Signature.JA_TENSE_AS_PLAIN:
        "{syllable}의 경음 [{canonical}]이 평음에 가깝게 약하게 들렸어요. "
        "목을 살짝 잠그고, 입김을 거의 내보내지 않은 채 짧고 단단하게 터뜨려 보세요.",
    # Track-Z: ㅟ — 입술 동그라미 시작 + ㅣ 도착.
    L1Signature.JA_VOWEL_WI_MERGER:
        "{syllable}의 [{canonical}]에서 앞부분 활음이 잘 들리지 않았어요. "
        "처음에 입술을 둥글게 모은 채로 짧게 시작해서 ㅣ 입 모양(입꼬리 옆으로)으로 미끄러져 가 보세요.",
    # Track-Z: JA 어두 평음 → 경음 인식. 한숨 쉬듯 부드럽게.
    L1Signature.JA_INITIAL_PLAIN_VOICING:
        "{syllable}의 어두 [{canonical}]이 [{realized}]처럼 더 단단하게 들렸어요. "
        "목과 어깨에 힘을 빼고, 입김 없이 한숨 쉬듯 가볍게 시작해 보세요 — 한국어 어두 평음은 부드러운 소리입니다.",

    # ===== WS3 VI expansion =====
    # Track-Z: VI 종성 → 성문 폐쇄. 한국어 받침은 입 안 자리에서 막아 마무리.
    L1Signature.VI_CODA_OBSTRUENT_GLOTTAL:
        "{syllable}의 받침 [{canonical}]이 목 안쪽에서 끊어진 듯 들렸어요. "
        "목으로 막지 말고 — ㄱ은 혓뿌리를 입천장 안쪽에, ㄷ은 혀끝을 윗니 뒤에, ㅂ은 두 입술을 다물어 입 안에서 짧게 막아 보세요.",
    # Track-Z: VI 격음 호기 부족 — 손바닥 cue.
    L1Signature.VI_ASPIRATION_DEFICIT:
        "{syllable}의 격음 [{canonical}]이 평음처럼 약하게 들렸어요. "
        "손바닥을 입 앞에 대고, 격음을 떼는 순간 강한 입김이 손바닥에 닿도록 'ㅎ'을 함께 터뜨리듯 발음해 보세요.",
    # Track-Z: 이중모음 단순화 — 활음 시작 + 본모음 도착.
    L1Signature.VI_DIPHTHONG_SIMPLIFICATION:
        "{syllable}의 [{canonical}]이 한 모음에 가깝게 들렸어요. "
        "처음에 활음(ㅣ 또는 ㅗ/ㅜ) 입 모양으로 짧게 시작해서 [{realized}] 입 모양으로 미끄러지듯 한 음절로 이어 보세요.",
    # Track-Z: VI 마찰음 실패 — 공기를 흘려보내기.
    L1Signature.VI_SIBILANT_FRICATIVE_FAILURE:
        "{syllable}의 [{canonical}]이 [{realized}]처럼 막힌 소리로 들렸어요. "
        "입을 막지 말고, 혀끝과 윗니 뒤 잇몸 사이로 좁은 틈을 만들어 공기를 길게 '쉿'하듯 흘려보내 보세요.",
    # Track-Z: VI 모음 흐림. 입 모양 또렷이 잡기 cue.
    L1Signature.VI_VOWEL_QUALITY_LAX:
        "{syllable}의 모음 [{canonical}]이 흐릿하게 들렸어요. "
        "입 모양을 한 번 더 분명히 잡고 — 거울 보면서 입꼬리·턱 벌림·입술 동그라미를 또렷이 만들어 발음해 보세요.",
    # Track-Z: VI 어두 평음 → 경음/격음 과잉. 어깨·목 힘 빼기.
    # phoneme-guides.ts VI_ONSET_LARYNGEAL_OVERSHOOT 와 같은 톤.
    L1Signature.VI_ONSET_LARYNGEAL_OVERSHOOT:
        "{syllable}의 어두 [{canonical}]이 [{realized}]처럼 더 강하게 들렸어요. "
        "어깨와 목에 힘을 빼고, 손바닥에 입김이 거의 안 닿을 만큼 한숨 쉬듯 부드럽게 시작해 보세요.",

    # ===== Cycle-2 expansion: VI =====
    # Track-Z: ㅜ↔ㅗ / ㅔ↔ㅣ 높이 — 턱 아래 손가락 cue (turn 벌어짐 확인).
    L1Signature.VI_VOWEL_HEIGHT_MERGER:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "손가락을 턱 아래에 대고 — ㅜ보다 ㅗ에서, ㅣ보다 ㅔ에서 턱이 살짝 더 떨어지는지 확인하며 발음해 보세요.",

    # ===== Cycle-3 expansion: ZH / JA =====
    # Track-Z: ZH 어두 평음 → 경음/격음 과잉.
    L1Signature.ZH_ONSET_LARYNGEAL_OVERSHOOT:
        "{syllable}의 어두 [{canonical}]이 [{realized}]처럼 더 강하게 들렸어요. "
        "어깨와 목에 힘을 빼고, 손바닥에 입김이 거의 안 닿을 만큼 한숨 쉬듯 부드럽게 시작해 보세요.",
    # Track-Z: ZH ㅜ↔ㅗ 높이.
    L1Signature.ZH_VOWEL_HEIGHT_MERGER:
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "손가락을 턱 아래에 대고 — ㅜ보다 ㅗ에서 턱이 살짝 더 떨어지는지 확인하며 발음해 보세요(입술은 둘 다 둥글게).",
    # Track-Z: JA 받침 비음 탈락 — 코 울림 유지 + 1박자 길게.
    L1Signature.JA_CODA_NASAL_OMISSION:
        "{syllable}의 종성 [{canonical}] 비음이 거의 들리지 않았어요. "
        "받침 위치(입술/혀끝/혀뿌리)에서 입을 정지하고 그동안 코로 한 박자 더 울림을 유지해 보세요.",

    # ===== Cycle-4 expansion: ZH / JA =====
    # Track-Z: ZH 활음 탈락.
    L1Signature.ZH_GLIDE_DROP:
        "{syllable}의 [{canonical}]에서 앞부분 활음이 잘 들리지 않았어요. "
        "처음에 'ㅣ' 입 모양(또는 'ㅗ/ㅜ' 모양)으로 짧게 시작해서 [{realized}] 입 모양으로 한 음절로 미끄러지듯 이어 보세요.",
    # Track-Z: JA 받침 ㄴ → ㅇ 후설화. 혀끝 분명히 붙이기.
    L1Signature.JA_CODA_NASAL_FRONTING:
        "{syllable}의 받침 [ㄴ]이 [ㅇ]에 가깝게 뒤로 빠져 발음됐어요. "
        "혀끝을 윗니 바로 뒤 잇몸에 분명히 붙인 채로 코로 소리를 내 보세요 — 혀가 뒤로 가지 않도록 합니다.",
    # Track-Z: JA ㅡ/ㅜ → ㅣ. 입꼬리 좌우 펴짐 줄이기.
    L1Signature.JA_VOWEL_FRONT_MERGER:
        "{syllable}의 [{canonical}]을 ㅣ에 가깝게 발음하셨어요. "
        "입꼬리를 양옆으로 당기지 말고 — ㅡ는 입술 평평하게 거의 닫고, ㅜ는 입술을 앞으로 동그랗게 모아 보세요.",

    # ===== Cycle-5 expansion: ZH / JA =====
    # Track-Z: ZH ㅡ 탈락/대체.
    L1Signature.ZH_VOWEL_EU_OMISSION:
        "{syllable}의 [ㅡ] 모음이 빠지거나 다른 소리로 바뀌었어요. "
        "입술을 옆으로 평평하게 펴고 입을 거의 닫은 채, 혀를 입천장에 가깝게 올려 짧게 '으' 소리를 분명히 내 보세요.",
    # Track-Z: ZH ㅡ/ㅜ → ㅣ.
    L1Signature.ZH_VOWEL_FRONT_MERGER:
        "{syllable}의 [{canonical}]을 ㅣ에 가깝게 발음하셨어요. "
        "입꼬리를 양옆으로 당기지 말고 — ㅡ는 입술 평평하게 거의 닫고, ㅜ는 입술을 앞으로 동그랗게 모아 보세요.",
    # Track-Z: JA ん → m 동화 전이.
    L1Signature.JA_CODA_NASAL_TO_M:
        "{syllable}의 종성 [{canonical}]이 [ㅁ]처럼 입술을 다물어 발음됐어요. "
        "입술은 다물지 말고 — ㄴ은 혀끝을 윗니 뒤에, ㅇ은 혀뿌리를 입천장 뒤쪽에 댄 채로 코로 소리를 내 보세요.",
    # ja-epenthesis-uu 후속: JA 종성 폐쇄음 탈락/모음 대체. 받침을 못 닫고
    # 모음으로 열어버리는 개음절 복구가 핵심 — ZH_CODA_OBSTRUENT_LOSS와 동일 톤.
    L1Signature.JA_CODA_OBSTRUENT_LOSS:
        "{syllable}의 받침 [{canonical}]이 잘 들리지 않거나 뒤에 모음이 따라 나왔어요. "
        "받침은 소리를 내는 게 아니라 입 모양을 만들고 멈추는 거예요 — "
        "ㄱ받침은 혓뿌리를 입천장 안쪽에, ㄷ받침은 혀끝을 윗니 뒤에, ㅂ받침은 두 입술을 붙여 그대로 멈춰 보세요.",
}


# ---------- Phonological process messages (mid priority) ----------
# Track-Z 2026-05-19: 각 음운 변동 규칙에 대해 (1) 표기 → 표면형 비교 설명 +
# (2) 학습자가 손가락으로 짚을 수 있는 motor cue 한 줄을 명시.
# 음운변화, 조음장애 유형 정의.md Part I 의 감지 규칙에서 음성학적 근거 추출.

PROCESS_MESSAGES: Final[dict[PhonologicalProcess, str]] = {
    # Track-Z: 받침 [ㄱ/ㄷ/ㅂ] + 후행 [ㄴ/ㅁ] → 받침이 [ㅇ/ㄴ/ㅁ]으로 비음화.
    # 행동: 받침을 코로 통하게 막 (입 안 자리는 같고 콧길만 열기).
    PhonologicalProcess.NASALIZATION:
        "{syllable}에 비음화가 있어요 — 받침 [ㄱ/ㄷ/ㅂ] 뒤 [ㄴ/ㅁ]이 오면 받침을 [ㅇ/ㄴ/ㅁ]으로 발음합니다. "
        "받침 자리(혀뿌리/혀끝/입술)에서 입을 막은 채 코로 소리를 빼 보세요.",
    # Track-Z: ㄴ↔ㄹ 만나면 둘 다 ㄹ. 행동: 혀끝을 윗니 뒤 잇몸에 댄 채 양옆으로
    # 공기를 흘려보내는 ㄹ을 두 번 연속.
    PhonologicalProcess.LATERALIZATION:
        "{syllable}에서 ㄴ과 ㄹ이 만나면 둘 다 [ㄹㄹ]로 발음해요. "
        "혀끝을 윗니 바로 뒤 잇몸에 댄 채로 두 번 연속 흘려보내듯 발음해 보세요.",
    # Track-Z: 받침 ㄷ/ㅌ + ㅣ → ㅈ/ㅊ 구개음화. 행동: 혀앞을 입천장 앞쪽에 대고
    # 'ㅈ/ㅊ' 자리로 옮겨 발음.
    PhonologicalProcess.PALATALIZATION:
        "{syllable}의 받침 [ㄷ/ㅌ]이 [ㅣ] 앞에서 [ㅈ/ㅊ]으로 발음돼요. "
        "혀끝 대신 혀의 앞부분을 입천장 앞쪽(딱딱한 곳)에 붙여 [ㅈ/ㅊ] 자리에서 소리를 내 보세요.",
    # Track-Z: 격음화 — 받침 + ㅎ → 격음. 행동: 받침을 떼는 순간 강한 입김 함께
    # 터뜨림.
    PhonologicalProcess.ASPIRATION:
        "{syllable}에서 받침과 ㅎ이 만나 격음 [ㅋ/ㅌ/ㅍ/ㅊ]으로 합쳐져요. "
        "받침을 떼는 순간 'ㅎ' 입김을 함께 터뜨려 — 손바닥을 입 앞에 대면 바람이 한 번에 닿아야 합니다.",
    # Track-Z: 경음화 — 받침 [ㄱ/ㄷ/ㅂ] 뒤 평음 → 경음. 행동: 짧고 단단하게,
    # 입김 거의 없이.
    PhonologicalProcess.TENSIFICATION_OBSTRUENT:
        "{syllable}의 받침 [ㄱ/ㄷ/ㅂ] 뒤 자음이 경음 [ㄲ/ㄸ/ㅃ/ㅆ/ㅉ]으로 바뀌어요. "
        "받침을 그대로 막은 채로 다음 자음을 짧고 단단하게 — 입김은 거의 내보내지 않고 터뜨려 보세요.",
    # Track-Z: 용언 어간말 비음/유음 뒤 어미 평음 → 경음.
    PhonologicalProcess.TENSIFICATION_NASAL_STEM:
        "{syllable}에서 용언 어간 받침 [ㄴ/ㅁ] 뒤 어미 자음이 경음으로 바뀌어요. "
        "받침에서 코울림을 유지하다가 어미 자음을 짧고 단단하게 — 목을 살짝 잠그고 터뜨려 보세요.",
    # Track-Z: 한자어 ㄹ 뒤 ㄷ/ㅅ/ㅈ → 경음.
    PhonologicalProcess.TENSIFICATION_SINOKOREAN_L:
        "{syllable}은 한자어 ㄹ 받침 뒤 [ㄷ/ㅅ/ㅈ]이 경음으로 발음되는 경우예요. "
        "ㄹ 받침에서 혀끝을 댄 채로 다음 자음을 짧고 단단하게 — 입김은 거의 내보내지 마세요.",
    # Track-Z: 관형사형 -(으)ㄹ 뒤 자음 → 경음.
    PhonologicalProcess.TENSIFICATION_PROSPECTIVE_L:
        "관형사형 -(으)ㄹ 뒤 자음이 경음으로 바뀌어요. {syllable} 뒷자음을 짧고 단단하게 — "
        "혀끝을 댄 채로 입김 없이 터뜨려 보세요.",
    # Track-Z: 합성어 사잇소리 — 뒷말 평음 → 경음.
    PhonologicalProcess.TENSIFICATION_COMPOUND:
        "{syllable}은 사이시옷이 들어간 합성어예요. 뒷자음을 평음 대신 경음으로 — "
        "짧고 단단하게, 목을 살짝 잠그고 발음해 보세요.",
    # Track-Z: ㅎ 탈락. 받침 ㅎ + 모음 → 받침 없이.
    PhonologicalProcess.H_DELETION:
        "{syllable}에서 받침 ㅎ이 모음 앞에서 떨어져요. "
        "받침 자리에서 멈추지 말고 모음을 자연스럽게 이어 발음해 보세요 — 'ㅎ' 입김이 들어가지 않게.",
    # Track-Z: 연음. 받침이 후행 모음 초성으로 이동. 행동: 끊지 않고 이어 발음.
    PhonologicalProcess.RESYLLABIFICATION:
        "{syllable}에서 받침이 뒷음절 ㅇ 자리로 넘어가요. "
        "받침에서 혀나 입술을 떼는 동시에 다음 모음으로 자연스럽게 이어 — 끊지 말고 한 호흡으로 발음해 보세요.",
    # Track-Z: 겹받침 단순화 — 둘 중 하나만.
    PhonologicalProcess.CLUSTER_SIMPLIFICATION:
        "{syllable}의 겹받침은 둘 중 한 자음만 발음해요. "
        "[{canonical}] 자리만 입 안에서 막아 멈춘 다음 그대로 끝내 보세요.",
    # Track-Z: 음절말 평파열음화 — 받침 7개로 중화. 미파(터뜨리지 않기).
    PhonologicalProcess.CODA_NEUTRALIZATION:
        "{syllable}의 받침은 [ㄱ/ㄴ/ㄷ/ㄹ/ㅁ/ㅂ/ㅇ] 7개 중 하나로만 발음돼요. "
        "받침에서 입 모양만 만들고 그대로 멈춰 보세요 — 떼는 순간 소리가 새지 않게.",
    # Track-Z: ㄴ 첨가 — 합성/파생어 경계 + 이/야/여/요/유.
    PhonologicalProcess.N_INSERTION:
        "{syllable} 사이에 [ㄴ] 소리가 추가돼요. "
        "앞 받침 자리에서 멈춘 뒤 혀끝을 윗니 뒤 잇몸에 살짝 댔다 떼며 짧은 ㄴ을 끼워 보세요.",
}


# ---------- Generic fallbacks ----------
# Track-Z 2026-05-19: 일반 fallback 도 motor cue 포함 — "입 모양 확인" 같은
# 추상적 안내 대신 "거울 보기 / 손바닥 입 앞에 대기 / 손가락을 턱 아래에 대기"
# 등 학습자가 즉시 실행할 수 있는 행동 제시.

GENERIC_MESSAGES: Final[dict[tuple[ErrorDomain, ErrorForm], str]] = {
    # SEGMENTAL_CONSONANT
    # Track-Z: 자음 대치 — 평/경/격 호기 양 또는 조음 위치 차이가 가장 흔한
    # 원인. PAIR_MOTOR_MESSAGES 가 더 구체적 cue 를 제공하면 builder 에서 그쪽을
    # 우선. 여기는 fallback.
    (ErrorDomain.SEGMENTAL_CONSONANT, ErrorForm.SUBSTITUTION):
        "{syllable}의 [{canonical}]을 [{realized}]로 발음하셨어요. "
        "혀가 닿는 자리(입술/혀끝/혀뿌리)와 입김 양을 다시 확인하고 [{canonical}] 자리로 또박또박 내 보세요.",
    (ErrorDomain.SEGMENTAL_CONSONANT, ErrorForm.OMISSION):
        "{syllable}의 [{canonical}] 소리가 들리지 않았어요. "
        "받침이라면 입 모양을 만들고 그대로 멈추고, 어두라면 혀와 입술을 분명히 댄 다음 또박또박 발음해 보세요.",
    (ErrorDomain.SEGMENTAL_CONSONANT, ErrorForm.INSERTION):
        "{syllable} 부근에 [{realized}] 자음이 더 들어갔어요. "
        "받침 자리에서 입을 떼는 순간 소리가 새지 않게 — 입 모양을 그대로 1초 유지하며 끊어 보세요.",
    (ErrorDomain.SEGMENTAL_CONSONANT, ErrorForm.DISTORTION):
        "{syllable}의 [{canonical}] 소리가 흐릿하게 들렸어요. "
        "혀가 닿는 자리를 또렷이 잡고, 거울 보면서 입술 모양·입김 양을 다시 한번 확인해 보세요.",
    # SEGMENTAL_VOWEL
    # Track-Z: 모음 대치 — 입 벌림, 입술 모양, 혀 높이 셋이 주된 변수.
    (ErrorDomain.SEGMENTAL_VOWEL, ErrorForm.SUBSTITUTION):
        "{syllable}의 [{canonical}]을 [{realized}]에 가깝게 발음하셨어요. "
        "거울 보면서 입술 모양(평평/동그라미)·턱 벌림·입꼬리 위치를 확인하고 [{canonical}] 입 모양을 또렷이 잡아 보세요.",
    (ErrorDomain.SEGMENTAL_VOWEL, ErrorForm.OMISSION):
        "{syllable}의 모음 [{canonical}]이 분명히 들리지 않았어요. "
        "입을 한 번 더 또렷이 벌리고 — 거울에서 입꼬리·턱 모양이 분명히 잡히도록 발음해 보세요.",
    (ErrorDomain.SEGMENTAL_VOWEL, ErrorForm.INSERTION):
        "{syllable} 뒤에 [{realized}] 모음이 더 들어갔어요. "
        "받침에서 입 모양을 만든 채로 1초 멈추고 — 다음 음절로 넘기지 마세요.",
    (ErrorDomain.SEGMENTAL_VOWEL, ErrorForm.DISTORTION):
        "{syllable}의 [{canonical}] 모음이 흐릿하게 들렸어요. "
        "입술 모양·턱 벌림을 거울로 또렷이 잡고 한 번 더 발음해 보세요.",
    # SUPRASEGMENTAL_SYLLABLE_STRUCTURE
    # Track-Z: 음절 구조 — 받침과 모음 경계가 흐려진 경우가 대부분.
    (ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE, ErrorForm.SUBSTITUTION):
        "{syllable}의 음절 구조가 다르게 들렸어요. "
        "받침에서 입을 막은 채로 멈추고, 다음 음절은 새로 시작 — 둘을 분명히 끊어 발음해 보세요.",
    (ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE, ErrorForm.OMISSION):
        "{syllable}의 일부 소리가 빠졌어요. "
        "음절 끝까지(받침까지) 입 모양을 만들고 그대로 멈춰 — 받침을 끝까지 유지해 보세요.",
    (ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE, ErrorForm.INSERTION):
        "{syllable} 옆에 [{realized}] 소리가 더 들어갔어요. "
        "받침 자리에서 입을 그대로 1초 붙여둔 채 멈춰 — 떼면서 모음이 새어 나오지 않게 발음해 보세요.",
    (ErrorDomain.SUPRASEGMENTAL_SYLLABLE_STRUCTURE, ErrorForm.DISTORTION):
        "{syllable}의 발음이 흐릿하게 들렸어요. "
        "음절을 또박또박 — 받침에서 입 모양을 만들고 멈춘 다음 다음 음절을 분명히 끊어 발음해 보세요.",
    # SUPRASEGMENTAL_PROSODY — 음향 진단 없이는 자세히 가이드 불가능.
    (ErrorDomain.SUPRASEGMENTAL_PROSODY, ErrorForm.SUBSTITUTION):
        "{syllable}의 억양이나 길이가 자연스럽지 않았어요. "
        "가이드 발음을 듣고 음높이 곡선과 음절 길이를 따라 발음해 보세요.",
    (ErrorDomain.SUPRASEGMENTAL_PROSODY, ErrorForm.DISTORTION):
        "{syllable}의 운율이 흐릿하게 들렸어요. "
        "가이드 발음의 자연스러운 강세·길이를 듣고 따라 해 보세요.",
    # PHONOLOGICAL_RULE_NONAPPLICATION
    # Track-Z: 음운 규칙 미적용 — 표기형 그대로 읽음. 표기↔표면 차이 안내.
    (ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION, ErrorForm.SUBSTITUTION):
        "{syllable}을 표기 그대로 읽으셨어요. 한국어 발음 규칙이 적용되어야 하는 자리예요 — "
        "표면형(실제 발음)으로 한 번 더 발음해 보세요.",
    (ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION, ErrorForm.OMISSION):
        "{syllable}을 표기 그대로 읽으셨어요. 한국어 발음 규칙이 적용되어야 하는 자리예요 — "
        "표면형(실제 발음)으로 한 번 더 발음해 보세요.",
    (ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION, ErrorForm.INSERTION):
        "{syllable}에 적용되어야 할 발음 규칙이 빠지고 다른 소리가 끼어들었어요. "
        "받침 자리에서 입을 막은 채로 다음 음절로 자연스럽게 이어 발음해 보세요.",
    (ErrorDomain.PHONOLOGICAL_RULE_NONAPPLICATION, ErrorForm.DISTORTION):
        "{syllable}에 적용되어야 할 발음 규칙이 약하게 들렸어요. "
        "가이드 발음의 받침·이어쓰기를 듣고 따라 발음해 보세요.",
    # PHONOLOGICAL_RULE_OVERAPPLICATION
    (ErrorDomain.PHONOLOGICAL_RULE_OVERAPPLICATION, ErrorForm.SUBSTITUTION):
        "{syllable}에 발음 규칙이 잘못 적용됐어요. "
        "이 단어는 표기 그대로 읽는 게 맞아요 — 받침을 표기된 자음 그대로 발음해 보세요.",
    (ErrorDomain.PHONOLOGICAL_RULE_OVERAPPLICATION, ErrorForm.OMISSION):
        "{syllable}에 불필요한 발음 규칙이 적용되어 한 소리가 빠졌어요. "
        "표기에 있는 자음을 모두 분명히 살려 발음해 보세요.",
    (ErrorDomain.PHONOLOGICAL_RULE_OVERAPPLICATION, ErrorForm.INSERTION):
        "{syllable}에 불필요한 소리가 더해졌어요. "
        "표기 그대로 — 더 보태지 말고 받침 자리에서 끊어 발음해 보세요.",
    (ErrorDomain.PHONOLOGICAL_RULE_OVERAPPLICATION, ErrorForm.DISTORTION):
        "{syllable}에 발음 규칙이 불필요하게 적용되어 흐릿하게 들렸어요. "
        "표기 그대로 또박또박 발음해 보세요.",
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
#
# Track-Z 2026-05-19: gentle motor cue added — 가이드 발음 따라 발음할 때 입
# 모양 / 입 벌림 / 입김 양 등 어디를 관찰해야 하는지 행동 차원에서 안내.
# 음향 진단 없이는 학습자-specific 진단 불가능하므로 비교 + 모방 중심.
LOW_CONFIDENCE_MESSAGES: Final[dict[ConfidenceBand, str]] = {
    ConfidenceBand.LOW:
        "{syllable}의 발음이 표준 발음과 살짝 다르게 들렸어요. "
        "가이드 발음을 한 번 더 들어 보고, 거울 보면서 입 모양과 입 벌림을 따라 해 보세요.",
    ConfidenceBand.VERY_LOW:
        "{syllable}의 발음이 표준 발음과 다르게 들렸어요. "
        "가이드 발음을 천천히 들어 본 다음, 입 모양·혀 위치·입김 양을 따라 잡고 다시 발음해 보세요.",
}


# Optional L1-aware overlay for LOW_CONFIDENCE_ARTICULATION — when an L1 is
# known we can keep the same wording but add a gentle "이 자리는 한국어 화자
# 발음과 입 모양이 살짝 달라요" framing.
#
# Track-Z 2026-05-19: ZH/JA/VI 별 모국어 음운 영향 한 줄 hint 추가. K-SAMPA 가
# 잡지 못해 LOW_CONFIDENCE 로 떨어진 음소라도 L1 알면 일반적 motor 방향
# (어두 평음 부드럽게 / 받침 모음 첨가 X / 모음 입 모양 또렷이) 제시 가능.
#
# 키는 ``(l1_value, ConfidenceBand)`` — l1_value 는 BE NationalCode 와 동일
# (CHINA/JAPAN/VIETNAM). builder._pick_template 가 l1 인자를 그대로 키로 사용.
LOW_CONFIDENCE_L1_MESSAGES: Final[dict[tuple[str, ConfidenceBand], str]] = {
    # ZH — 평·경·격 호기 양 + 모음 입술 모양이 가장 흔한 흐림 원인.
    ("CHINA", ConfidenceBand.LOW):
        "{syllable}의 발음이 표준 발음과 살짝 다르게 들렸어요. "
        "가이드 발음을 한 번 더 들어 보고, 입김 세기와 입술 모양(평평/동그라미)을 거울로 따라 해 보세요.",
    ("CHINA", ConfidenceBand.VERY_LOW):
        "{syllable}의 발음이 표준 발음과 다르게 들렸어요. "
        "가이드 발음을 천천히 들어 본 다음, 평음은 입김 약하게·격음은 손바닥에 바람 닿게·경음은 짧고 단단하게 — 입김 세기를 살펴 다시 발음해 보세요.",
    # JA — 받침 처리, 평/경/격 호기, ㄹ 두드림이 흔한 흐림 원인.
    ("JAPAN", ConfidenceBand.LOW):
        "{syllable}의 발음이 표준 발음과 살짝 다르게 들렸어요. "
        "가이드 발음을 한 번 더 들어 보고, 받침에서 모음이 따라 나오지 않도록 입 모양을 그대로 멈춰 보세요.",
    ("JAPAN", ConfidenceBand.VERY_LOW):
        "{syllable}의 발음이 표준 발음과 다르게 들렸어요. "
        "가이드 발음을 천천히 들어 본 다음, 받침을 막은 채 멈추고·입김 세기를 가볍게·ㅓ/ㅗ 입술 모양을 또렷이 잡아 다시 발음해 보세요.",
    # VI — 받침 ㄹ, 경음, 모음 입 벌림이 흔한 흐림 원인.
    ("VIETNAM", ConfidenceBand.LOW):
        "{syllable}의 발음이 표준 발음과 살짝 다르게 들렸어요. "
        "가이드 발음을 한 번 더 들어 보고, 받침이 있다면 혀끝이나 입술을 댄 채로 멈추고 끝내 보세요.",
    ("VIETNAM", ConfidenceBand.VERY_LOW):
        "{syllable}의 발음이 표준 발음과 다르게 들렸어요. "
        "가이드 발음을 천천히 들어 본 다음, 받침 ㄹ은 혀끝을 댄 채 멈추고·경음은 짧고 단단하게·모음 입 모양을 또렷이 잡아 다시 발음해 보세요.",
}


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
    # ja-epenthesis-uu 후속: JA 종성 폐쇄음 탈락/첨가 (밥→바브 처럼 받침을 못
    # 닫고 모음으로 여는 형태). 받침에서 입을 닫고 멈추는 연습용 단어.
    L1Signature.JA_CODA_OBSTRUENT_LOSS: ["밥·바브", "책·채그", "컵·커브", "한국·한구"],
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


# ---------- Phoneme-pair motor instruction bank ----------
#
# Track-Z 2026-05-19: 같은 한국어 음소 쌍 (canonical, realized) 에 대해, L1
# 시그니처가 매칭되지 않았더라도 학습자에게 줄 수 있는 일반 motor 안내.
#
# 사용처 — ``builder._pick_template`` 가 다음 순서로 폴백한다:
#   1. L1_MESSAGES[l1_signature]   (있을 때, 가장 specific)
#   2. PROCESS_MESSAGES[process]   (음운 규칙 미적용 케이스)
#   3. PAIR_MOTOR_MESSAGES[(canon, realized)]  (★ NEW — Track-Z)
#   4. GENERIC_MESSAGES[(domain, form)]  (마지막 fallback)
#
# 따라서 이 dict 의 키는 (canon, realized) 또는 (canon, None) 형식 — 음소 단위
# 의 raw 대조만 가지고도 학습자가 행동할 수 있는 motor cue 를 제공한다.
#
# 톤: L1_MESSAGES 와 동일 — 2 문장 이내, 진단 + 행동 유도. {syllable}/{canonical}
# /{realized} 슬롯 사용. 음향 단서(VOT, F0) 노출 X.
#
# 음성학적 근거: docs/음운변화, 조음장애 유형 정의.md Part II-A (SUBSTITUTION) +
# Part II-B (SEGMENTAL_CONSONANT/VOWEL) 의 자질별 하위 분류
# (LARYNGEAL_3WAY / LIQUID_VARIANT / CODA_RELEASE / SIBILANT, MONOPHTHONG /
# DIPHTHONG_GLIDE) 에서 추출.
PAIR_MOTOR_MESSAGES: Final[dict[tuple[str, str | None], str]] = {
    # === Laryngeal 3-way (평/경/격) ===
    # 평음 → 격음: 입김이 너무 셈. 한숨 쉬듯 부드럽게.
    ("k0", "kh"):
        "{syllable}의 [ㄱ]을 [ㅋ]에 가깝게 강하게 발음하셨어요. "
        "손바닥을 입 앞에 대고, 입김이 거의 안 닿을 만큼 한숨 쉬듯 부드럽게 시작해 보세요.",
    ("t0", "th"):
        "{syllable}의 [ㄷ]을 [ㅌ]에 가깝게 강하게 발음하셨어요. "
        "손바닥을 입 앞에 대고, 입김이 거의 안 닿을 만큼 한숨 쉬듯 부드럽게 시작해 보세요.",
    ("p0", "ph"):
        "{syllable}의 [ㅂ]을 [ㅍ]에 가깝게 강하게 발음하셨어요. "
        "손바닥을 입 앞에 대고, 입김이 거의 안 닿을 만큼 한숨 쉬듯 부드럽게 시작해 보세요.",
    ("c0", "ch"):
        "{syllable}의 [ㅈ]을 [ㅊ]에 가깝게 강하게 발음하셨어요. "
        "손바닥을 입 앞에 대고, 입김이 거의 안 닿을 만큼 한숨 쉬듯 부드럽게 시작해 보세요.",
    # 평음 → 경음: 후두 긴장 너무 셈. 어깨·목 힘 빼고.
    ("k0", "kk"):
        "{syllable}의 [ㄱ]을 [ㄲ]에 가깝게 단단하게 발음하셨어요. "
        "어깨와 목에 힘을 빼고 — 한숨 쉬듯 가볍게 시작해 보세요.",
    ("t0", "tt"):
        "{syllable}의 [ㄷ]을 [ㄸ]에 가깝게 단단하게 발음하셨어요. "
        "어깨와 목에 힘을 빼고 — 한숨 쉬듯 가볍게 시작해 보세요.",
    ("p0", "pp"):
        "{syllable}의 [ㅂ]을 [ㅃ]에 가깝게 단단하게 발음하셨어요. "
        "어깨와 목에 힘을 빼고 — 한숨 쉬듯 가볍게 시작해 보세요.",
    ("c0", "cc"):
        "{syllable}의 [ㅈ]을 [ㅉ]에 가깝게 단단하게 발음하셨어요. "
        "어깨와 목에 힘을 빼고 — 한숨 쉬듯 가볍게 시작해 보세요.",
    # 격음 → 평음: 입김 부족.
    ("kh", "k0"):
        "{syllable}의 [ㅋ]이 [ㄱ]처럼 약하게 들렸어요. "
        "격음은 떼는 순간 강한 입김이 함께 나와야 — 손바닥을 입 앞에 대고 바람이 확 닿도록 발음해 보세요.",
    ("th", "t0"):
        "{syllable}의 [ㅌ]이 [ㄷ]처럼 약하게 들렸어요. "
        "격음은 떼는 순간 강한 입김이 함께 나와야 — 손바닥을 입 앞에 대고 바람이 확 닿도록 발음해 보세요.",
    ("ph", "p0"):
        "{syllable}의 [ㅍ]이 [ㅂ]처럼 약하게 들렸어요. "
        "격음은 떼는 순간 강한 입김이 함께 나와야 — 손바닥을 입 앞에 대고 바람이 확 닿도록 발음해 보세요.",
    ("ch", "c0"):
        "{syllable}의 [ㅊ]이 [ㅈ]처럼 약하게 들렸어요. "
        "격음은 떼는 순간 강한 입김이 함께 나와야 — 손바닥을 입 앞에 대고 바람이 확 닿도록 발음해 보세요.",
    # 경음 → 평음: 후두 긴장 부족.
    ("kk", "k0"):
        "{syllable}의 [ㄲ]이 [ㄱ]처럼 부드럽게 들렸어요. "
        "목을 살짝 잠그고, 입김 없이 짧고 단단하게 — 거울에서 입꼬리에 힘이 들어가는지 확인해 보세요.",
    ("tt", "t0"):
        "{syllable}의 [ㄸ]이 [ㄷ]처럼 부드럽게 들렸어요. "
        "목을 살짝 잠그고, 입김 없이 짧고 단단하게 — 거울에서 입꼬리에 힘이 들어가는지 확인해 보세요.",
    ("pp", "p0"):
        "{syllable}의 [ㅃ]이 [ㅂ]처럼 부드럽게 들렸어요. "
        "목을 살짝 잠그고, 입김 없이 짧고 단단하게 — 거울에서 입꼬리에 힘이 들어가는지 확인해 보세요.",
    ("cc", "c0"):
        "{syllable}의 [ㅉ]이 [ㅈ]처럼 부드럽게 들렸어요. "
        "목을 살짝 잠그고, 입김 없이 짧고 단단하게 — 거울에서 입꼬리에 힘이 들어가는지 확인해 보세요.",

    # === Sibilant tense (ㅅ/ㅆ) ===
    ("ss", "s0"):
        "{syllable}의 [ㅆ]이 [ㅅ]처럼 약하게 들렸어요. "
        "입꼬리에 힘을 주고 공기 통로를 좁혀 — 짧게 '쉿'하는 느낌으로 더 날카롭게 내 보세요.",
    ("s0", "ss"):
        "{syllable}의 [ㅅ]을 [ㅆ]처럼 너무 단단하게 발음하셨어요. "
        "입꼬리에 힘을 빼고 공기를 부드럽게 흘려보내 보세요.",

    # === Liquid / nasal ===
    ("ll", "nn"):
        "{syllable}의 [ㄹ]을 [ㄴ]에 가깝게 발음하셨어요. "
        "ㄴ은 혀끝을 댄 채로 멈추지만, ㄹ은 혀끝으로 윗니 뒤 잇몸을 한 번 톡 치고 떼어야 — 두 소리의 혀 움직임을 구분해 보세요.",
    ("nn", "ll"):
        "{syllable}의 [ㄴ]을 [ㄹ]에 가깝게 발음하셨어요. "
        "혀끝을 윗니 뒤 잇몸에 댄 채 그대로 멈추고 — 코로 소리를 내 보세요. ㄴ은 떼지 않습니다.",

    # === Coda nasal confusions (ㄴ/ㅁ/ㅇ) ===
    ("nn", "ng"):
        "{syllable}의 받침 [ㄴ]을 [ㅇ]에 가깝게 발음하셨어요. "
        "혀끝을 윗니 바로 뒤 잇몸에 분명히 붙인 채로 코로 소리를 내 보세요 — 혀가 뒤로 가지 않도록.",
    ("ng", "nn"):
        "{syllable}의 받침 [ㅇ]을 [ㄴ]에 가깝게 발음하셨어요. "
        "혀끝은 떼고 혀뿌리를 입천장 뒤쪽에 댄 채로 코로 소리를 내 보세요.",
    ("nn", "mm"):
        "{syllable}의 받침 [ㄴ]을 [ㅁ]에 가깝게 발음하셨어요. "
        "입술은 다물지 말고 — 혀끝을 윗니 바로 뒤 잇몸에 댄 채로 코로 소리를 내 보세요.",
    ("mm", "nn"):
        "{syllable}의 받침 [ㅁ]을 [ㄴ]에 가깝게 발음하셨어요. "
        "혀는 어디에도 대지 말고 — 두 입술을 꼭 다물고 코로 소리를 내 보세요.",
    ("mm", "ng"):
        "{syllable}의 받침 [ㅁ]을 [ㅇ]에 가깝게 발음하셨어요. "
        "혀는 입천장에 대지 말고 — 두 입술을 꼭 다물고 코로 소리를 내 보세요.",
    ("ng", "mm"):
        "{syllable}의 받침 [ㅇ]을 [ㅁ]에 가깝게 발음하셨어요. "
        "입술은 다물지 말고 — 혀뿌리를 입천장 뒤쪽에 댄 채로 코로 소리를 내 보세요.",

    # === Vowel monophthong contrasts ===
    # ㅓ↔ㅗ — 입술 모양 (평평/동그라미).
    ("vv", "oo"):
        "{syllable}의 [ㅓ]를 [ㅗ]에 가깝게 발음하셨어요. "
        "입술을 둥글리지 말고 — 거울 보면서 입꼬리가 양옆으로 살짝 당겨지는지 확인하며 평평하게 펴 보세요.",
    ("oo", "vv"):
        "{syllable}의 [ㅗ]를 [ㅓ]에 가깝게 발음하셨어요. "
        "거울 보면서 입술을 동그랗게 모으고 — 입꼬리가 양옆으로 펴지지 않도록 발음해 보세요.",
    # ㅡ↔ㅜ — 입술 모양.
    ("xx", "uu"):
        "{syllable}의 [ㅡ]를 [ㅜ]에 가깝게 발음하셨어요. "
        "입술을 앞으로 모으지 말고 — 미소짓듯 입꼬리를 양옆으로 평평하게 펴 보세요.",
    ("uu", "xx"):
        "{syllable}의 [ㅜ]를 [ㅡ]에 가깝게 발음하셨어요. "
        "입술을 양옆으로 펴지 말고 — 휘파람 불듯 앞으로 동그랗게 모아 보세요.",
    # ㅓ↔ㅡ — 턱 벌림 차이 (입술은 둘 다 평평).
    ("vv", "xx"):
        "{syllable}의 [ㅓ]를 [ㅡ]에 가깝게 발음하셨어요. "
        "입을 조금 더 벌리고 — 혀를 중간 높이로 두어 ㅓ 자리를 잡아 보세요.",
    ("xx", "vv"):
        "{syllable}의 [ㅡ]를 [ㅓ]에 가깝게 발음하셨어요. "
        "입을 거의 닫고 — 혀를 입천장에 가깝게 올려 짧게 발음해 보세요.",
    # ㅏ↔ㅔ — 턱 벌림 + 입꼬리.
    ("aa", "ee"):
        "{syllable}의 [ㅏ]를 [ㅔ]에 가깝게 발음하셨어요. "
        "입을 더 크게 벌리고 — 혀를 가운데에 두어 ㅏ 자리를 잡아 보세요.",
    ("ee", "aa"):
        "{syllable}의 [ㅔ]를 [ㅏ]에 가깝게 발음하셨어요. "
        "입을 너무 크게 벌리지 말고 — 입꼬리를 양옆으로 당기며 혀를 살짝 앞으로 두어 보세요.",
    # ㅗ↔ㅜ — 턱 벌림 (입술은 둘 다 동그라미).
    ("oo", "uu"):
        "{syllable}의 [ㅗ]를 [ㅜ]에 가깝게 발음하셨어요. "
        "손가락을 턱 아래에 대고 — ㅗ에서 턱이 살짝 더 떨어지는지 확인하며 발음해 보세요.",
    ("uu", "oo"):
        "{syllable}의 [ㅜ]를 [ㅗ]에 가깝게 발음하셨어요. "
        "손가락을 턱 아래에 대고 — ㅜ에서 턱이 거의 닫혀 있는지 확인하며 발음해 보세요.",
    # ㅔ↔ㅣ — 턱 벌림.
    ("ee", "ii"):
        "{syllable}의 [ㅔ]를 [ㅣ]에 가깝게 발음하셨어요. "
        "손가락을 턱 아래에 대고 — ㅔ에서 턱이 살짝 더 떨어지는지 확인하며 발음해 보세요.",
    ("ii", "ee"):
        "{syllable}의 [ㅣ]를 [ㅔ]에 가깝게 발음하셨어요. "
        "손가락을 턱 아래에 대고 — ㅣ에서 턱이 거의 닫혀 있고 입꼬리가 더 당겨지는지 확인해 보세요.",

    # === Diphthong → monophthong drops ===
    # 활음이 빠진 경우. 시작 입 모양 명시.
    ("ya", "aa"):
        "{syllable}의 [ㅑ]에서 앞부분 활음(ㅣ)이 빠졌어요. "
        "처음에 'ㅣ' 입 모양으로 짧게 시작해서 'ㅏ' 입 모양으로 미끄러지듯 한 음절로 이어 보세요.",
    ("yv", "vv"):
        "{syllable}의 [ㅕ]에서 앞부분 활음(ㅣ)이 빠졌어요. "
        "처음에 'ㅣ' 입 모양으로 짧게 시작해서 'ㅓ' 입 모양으로 미끄러지듯 한 음절로 이어 보세요.",
    ("yo", "oo"):
        "{syllable}의 [ㅛ]에서 앞부분 활음(ㅣ)이 빠졌어요. "
        "처음에 'ㅣ' 입 모양으로 짧게 시작해서 'ㅗ' 입 모양으로 미끄러지듯 한 음절로 이어 보세요.",
    ("yu", "uu"):
        "{syllable}의 [ㅠ]에서 앞부분 활음(ㅣ)이 빠졌어요. "
        "처음에 'ㅣ' 입 모양으로 짧게 시작해서 'ㅜ' 입 모양으로 미끄러지듯 한 음절로 이어 보세요.",
    ("wa", "aa"):
        "{syllable}의 [ㅘ]에서 앞부분 활음(ㅗ/ㅜ)이 빠졌어요. "
        "처음에 입술을 동그랗게 모은 채 짧게 시작해서 'ㅏ' 입 모양으로 미끄러지듯 한 음절로 이어 보세요.",
    ("wi", "ii"):
        "{syllable}의 [ㅟ]에서 앞부분 활음이 빠졌어요. "
        "처음에 입술을 동그랗게 모은 채 짧게 시작해서 'ㅣ' 입 모양(입꼬리 양옆)으로 미끄러지듯 이어 보세요.",
    ("xi", "ii"):
        "{syllable}의 [ㅢ]가 [ㅣ]에 가깝게 발음됐어요. "
        "처음에 'ㅡ' 입 모양(평평하게)으로 시작해 'ㅣ' 입 모양으로 빠르게 이어 한 음절로 들리게 발음해 보세요.",
    ("xi", "uu"):
        "{syllable}의 [ㅢ]가 [ㅜ]에 가깝게 발음됐어요. "
        "입술을 동그랗게 모으지 말고 — 'ㅡ' 입 모양(평평하게)으로 시작해 'ㅣ' 입 모양으로 빠르게 이어 발음해 보세요.",
    ("wv", "vv"):
        "{syllable}의 [ㅝ]에서 앞부분 활음이 빠졌어요. "
        "처음에 입술을 동그랗게 모은 채 짧게 시작해서 'ㅓ' 입 모양으로 미끄러지듯 한 음절로 이어 보세요.",
    ("we", "ee"):
        "{syllable}의 [ㅞ]에서 앞부분 활음이 빠졌어요. "
        "처음에 입술을 동그랗게 모은 채 짧게 시작해서 'ㅔ' 입 모양으로 미끄러지듯 한 음절로 이어 보세요.",

    # === Coda obstruent loss (받침 탈락) ===
    ("k0", None):
        "{syllable}의 받침 [ㄱ]이 들리지 않았어요. "
        "혀뿌리를 입천장 안쪽에 댄 채로 입을 막고 그대로 멈춰 보세요 — 받침은 소리를 내는 게 아니라 입 모양을 만드는 것입니다.",
    ("t0", None):
        "{syllable}의 받침 [ㄷ]이 들리지 않았어요. "
        "혀끝을 윗니 바로 뒤 잇몸에 댄 채로 그대로 멈춰 보세요 — 받침은 소리를 내는 게 아니라 입 모양을 만드는 것입니다.",
    ("p0", None):
        "{syllable}의 받침 [ㅂ]이 들리지 않았어요. "
        "두 입술을 꼭 다물고 그대로 멈춰 보세요 — 받침은 소리를 내는 게 아니라 입 모양을 만드는 것입니다.",
    ("ll", None):
        "{syllable}의 받침 [ㄹ]이 들리지 않았어요. "
        "혀끝을 윗니 바로 뒤 잇몸에 댄 다음 떼지 않고 1초 멈춰 보세요 — 받침 ㄹ은 톡 치지 않고 댄 채로 끝납니다.",
    ("nn", None):
        "{syllable}의 받침 [ㄴ]이 들리지 않았어요. "
        "혀끝을 윗니 바로 뒤 잇몸에 댄 채로 코로 끝까지 소리를 빼 보세요.",
    ("mm", None):
        "{syllable}의 받침 [ㅁ]이 들리지 않았어요. "
        "두 입술을 꼭 다물고 코로 끝까지 소리를 빼 보세요.",
    ("ng", None):
        "{syllable}의 받침 [ㅇ]이 들리지 않았어요. "
        "혀뿌리를 입천장 뒤쪽에 댄 채로 코로 끝까지 소리를 빼 보세요.",

    # === 어두 평음 ↔ 격음 (ㅎ → ㄱ/ㅋ 같은 어두 자음 혼동) ===
    # ㅎ 관련은 음성학적으로 다양한 케이스 — 일반적 안내.
    ("hh", "k0"):
        "{syllable}의 [ㅎ]을 [ㄱ]에 가깝게 발음하셨어요. "
        "ㅎ은 혀가 입천장에 닿지 않고 — 목구멍을 살짝 열어 한숨 쉬듯 입김만 내보내는 소리입니다.",
    ("hh", "kh"):
        "{syllable}의 [ㅎ]을 [ㅋ]에 가깝게 발음하셨어요. "
        "ㅎ은 혀가 입천장에 닿지 않고 — 목구멍을 살짝 열어 한숨 쉬듯 입김만 내보내는 소리입니다.",
}


__all__ = [
    "DRILL_BANK",
    "GENERIC_MESSAGES",
    "KSAMPA_TO_JAMO",
    "L1_MESSAGES",
    "LOW_CONFIDENCE_L1_MESSAGES",
    "LOW_CONFIDENCE_MESSAGES",
    "PAIR_DRILL_BANK",
    "PAIR_MOTOR_MESSAGES",
    "PROCESS_MESSAGES",
    "render_phoneme",
]
