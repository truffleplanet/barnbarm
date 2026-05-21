"""학습자 발음 약점 집계 — wordResults → 상위 L1Signature 약점 리스트.

speech-worker는 발음 분석 결과(``wordResults``)에 음소별 진단을 카멜케이스
딕셔너리로 실어 보낸다. 회화 워커가 그 직전 분석 결과를 ai-service로부터
``priorWordResults``로 전달받으면, 본 모듈은 거기서 **반복된 L1Signature를
빈도순으로 1~2개만 뽑아** prompt에 주입할 컨텍스트로 변환한다.

설계 원칙:
    * 음소 노이즈 1회성은 제외 — ``frequency >= 1``이지만 prompt에 노출되는 건
      Top-K(기본 2) 안의 빈도 높은 시그니처에 한정. 빈도가 동률이면 enum
      선언 순서대로(=문서 §II-C 기준)를 따른다.
    * 라벨 / drill 힌트는 speech-worker의 ``labels.py``와
      ``bareun_feedback.templates`` 의 부분 복사. conversation-worker가
      bareun-feedback / bareun-scoring (jiwer) 까지 끌고 오지 않도록 의도적으로
      flat 데이터 테이블만 들고 있다. 라벨/드릴 추가 시 두 곳을 같이 손봐야 하는
      대신 의존 그래프가 가볍다.
    * 본 모듈은 stateless. 호출자가 wordResults를 채워 넘기지 않거나 빈
      리스트를 주면 그대로 빈 결과를 돌려준다 — 약점 없는 첫 답변에서도
      Prompt 흐름이 깨지지 않도록.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from pydantic import BaseModel, Field

from bareun_common.taxonomy import L1, L1Signature


# ---------- L1 사용자 노출 라벨 ----------

# speech-worker의 ``adapters/labels.py::L1_SIGNATURE_LABELS`` 와 동일.
# Source of truth: AI/docs/contracts/be-ai-contract.md §`feedback[].type` 룩업.
# 두 곳이 어긋나면 학습자가 결과 패널과 prompt에서 다른 한국어 라벨을
# 보게 된다 — 라벨 추가 시 동일 dict로 같이 수정한다.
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


# ---------- L1 → 한국어 디스플레이 명 ----------

L1_LANG_DISPLAY: dict[L1, str] = {
    L1.ZH: "중국어",
    L1.JA: "일본어",
    L1.VI: "베트남어",
}


# ---------- Drill 힌트 단어 (prompt에 노출) ----------

# ``bareun_feedback.templates.DRILL_BANK`` 중 L1Signature 키만 발췌.
# 짧은 단어 위주 — LLM이 시나리오 맥락에 자연스럽게 녹일 수 있도록.
DRILL_HINTS: dict[L1Signature, list[str]] = {
    L1Signature.VI_CODA_LIQUID_LOSS: ["달", "물", "겨울", "하늘", "별"],
    L1Signature.JA_VOWEL_EPENTHESIS_OPEN_SYLLABLE: ["책", "밥", "컵", "한국", "맛"],
    L1Signature.ZH_LARYNGEAL_3WAY_CONFUSION: ["가구", "카구", "까구", "달다", "딸다", "탈다"],
    L1Signature.JA_LARYNGEAL_3WAY_CONFUSION: ["가구", "카구", "까구", "달다", "딸다", "탈다"],
    L1Signature.VI_TENSE_CONSONANT_FAILURE: ["빵", "꿀", "딸기", "쌀", "찌개"],
    L1Signature.JA_SIBILANT_TENSE_CONFUSION: ["사다", "싸다", "쓰다", "쌀"],
    L1Signature.ZH_VOWEL_EO_O_MERGER: ["어머니", "오모니", "거기", "고기"],
    L1Signature.JA_VOWEL_EO_O_MERGER: ["어머니", "오모니", "거기", "고기"],
    L1Signature.ZH_VOWEL_EU_U_MERGER: ["그림", "구림", "음식", "움식"],
    L1Signature.JA_VOWEL_EU_U_MERGER: ["그림", "구림", "음식", "움식"],
    L1Signature.JA_GLIDE_DROP: ["야구", "여자", "요리", "유리"],
    L1Signature.VI_DIPHTHONG_UI_FAILURE: ["의사", "회의", "민주주의"],
    L1Signature.VI_VOWEL_BACK_MERGER: ["거리", "구리", "고리", "어머", "오모"],
    L1Signature.VI_CODA_NASAL_MERGER: ["산", "상", "감", "강", "한국", "항국"],
    L1Signature.ZH_CODA_NASAL_CONFUSION: ["산", "상", "감", "강", "한국", "항국"],
    L1Signature.ZH_CODA_OBSTRUENT_LOSS: ["밥", "책", "옷", "꽃"],
    L1Signature.ZH_LIQUID_RETROFLEX: ["라디오", "사람", "달"],
    L1Signature.JA_LIQUID_LATERAL: ["라디오", "사람", "달"],
    L1Signature.VI_INITIAL_PLAIN_VOICED: ["가다", "다리", "바다", "지구"],
    L1Signature.VI_NORTHERN_R_FRICATIVE: ["라디오", "리본", "로마", "노래"],
    L1Signature.ZH_CODA_NASAL_MERGE_N_NG: ["반", "방", "신", "싱", "한", "항"],
    L1Signature.ZH_LIQUID_NASAL_CONFUSION: ["나라", "라라", "노래", "로래", "물", "문"],
    L1Signature.ZH_ASPIRATION_DEFICIT: ["칼", "갈", "타다", "다다", "파다", "바다"],
    L1Signature.ZH_VOWEL_EO_EU_CONFUSION: ["어른", "으른", "거기", "그기", "버스", "브스"],
    L1Signature.ZH_FINAL_STOP_RELEASE: ["밥", "책", "옷"],
    L1Signature.JA_CODA_NASAL_TO_N: ["감", "간", "강", "참", "찬", "창"],
    L1Signature.JA_HEAVY_ASPIRATION: ["가다", "카다", "다리", "타리", "비다", "피다"],
    L1Signature.JA_TENSE_AS_PLAIN: ["깨다", "개다", "또박", "도박", "빨래", "발래"],
    L1Signature.JA_VOWEL_WI_MERGER: ["위", "이", "쉬다", "시다", "취미", "치미"],
    L1Signature.JA_INITIAL_PLAIN_VOICING: ["고기", "꼬기", "다리", "따리", "비", "삐"],
    L1Signature.VI_CODA_OBSTRUENT_GLOTTAL: ["밥", "책", "옷", "박", "맛"],
    L1Signature.VI_ASPIRATION_DEFICIT: ["코", "고", "타다", "다다", "파도", "바도"],
    L1Signature.VI_DIPHTHONG_SIMPLIFICATION: ["요리", "오리", "야구", "아구", "위", "이"],
    L1Signature.VI_SIBILANT_FRICATIVE_FAILURE: ["사람", "다람", "수업", "두업", "시간", "디간"],
    L1Signature.VI_VOWEL_QUALITY_LAX: ["가", "아", "기", "이", "구", "우"],
    L1Signature.VI_ONSET_LARYNGEAL_OVERSHOOT: ["가구", "까구", "카구", "다리", "따리", "타리"],
    L1Signature.VI_VOWEL_HEIGHT_MERGER: ["오리", "우리", "고기", "구기", "네", "니"],
    L1Signature.ZH_ONSET_LARYNGEAL_OVERSHOOT: ["가구", "까구", "카구", "다리", "따리", "타리"],
    L1Signature.ZH_VOWEL_HEIGHT_MERGER: ["오리", "우리", "고기", "구기", "구두", "고두"],
    L1Signature.JA_CODA_NASAL_OMISSION: ["산", "강", "감", "한국", "공원"],
    L1Signature.ZH_GLIDE_DROP: ["야구", "여자", "요리", "유리", "과자"],
    L1Signature.JA_CODA_NASAL_FRONTING: ["산", "반", "한", "전", "신"],
    L1Signature.JA_VOWEL_FRONT_MERGER: ["그림", "음식", "구두", "수업"],
    # Cycle-5 expansion — ZH / JA
    L1Signature.ZH_VOWEL_EU_OMISSION: ["그림", "음식", "으른", "스스로"],
    L1Signature.ZH_VOWEL_FRONT_MERGER: ["구두", "수업", "우리"],
    L1Signature.JA_CODA_NASAL_TO_M: ["산", "한", "강", "전"],
    # ja-epenthesis-uu 후속 — JA 종성 폐쇄음 탈락/모음 첨가
    L1Signature.JA_CODA_OBSTRUENT_LOSS: ["밥", "책", "컵", "한국", "맛"],
}


# ---------- 출력 모델 ----------


class WeakSignature(BaseModel):
    """학습자의 반복 약점 1건.

    LLM prompt에 주입하기 위한 최소 단위. ``hint_words``는 LLM이 다음 질문에
    자연스럽게 녹일 수 있도록 짧은 단어 목록을 그대로 제공한다.
    """

    l1_signature: str
    label: str
    frequency: int = Field(ge=1)
    hint_words: list[str] = Field(default_factory=list)


# ---------- 추출 함수 ----------


_TOP_K_DEFAULT = 2
# 빈도 1짜리도 신호로 받을지(=학습자가 처음 발견한 패턴 즉시 강조)는 운영
# 정책. 현재는 1 이상이면 후보로 두고 _TOP_K_DEFAULT로 자른다.
_MIN_FREQUENCY = 1


def _signature_counter(word_results: list[dict[str, Any]]) -> Counter[str]:
    """wordResults dict 리스트에서 L1Signature 값 등장 빈도를 센다.

    ``feedback[].l1Signature``와 ``phonemeResults[].l1Signature``를 모두 본다 —
    두 경로가 동일 시그니처를 surface 했을 때 한 번만 카운트하기 위해 (word,
    signature) 쌍을 ``seen`` 으로 dedup 한다. 즉 한 단어 안에 같은 시그니처가
    여러 phoneme에서 fire 해도 빈도 +1.
    """
    counter: Counter[str] = Counter()
    for word in word_results:
        if not isinstance(word, dict):
            continue
        seen: set[str] = set()
        feedback = word.get("feedback") or []
        if isinstance(feedback, list):
            for fb in feedback:
                if not isinstance(fb, dict):
                    continue
                sig = fb.get("l1Signature")
                if isinstance(sig, str):
                    seen.add(sig)
        phonemes = word.get("phonemeResults") or []
        if isinstance(phonemes, list):
            for ph in phonemes:
                if not isinstance(ph, dict):
                    continue
                sig = ph.get("l1Signature")
                if isinstance(sig, str):
                    seen.add(sig)
        for sig in seen:
            counter[sig] += 1
    return counter


def extract_user_weaknesses(
    word_results: list[dict[str, Any]] | None,
    top_k: int = _TOP_K_DEFAULT,
) -> list[WeakSignature]:
    """직전 wordResults에서 학습자가 자주 틀린 L1Signature 상위 K개 추출.

    ``word_results`` 가 None / 빈 리스트 / 알 수 없는 시그니처만 가지면 빈
    리스트를 돌려준다 — 호출자(_build_messages)는 빈 결과를 받아 약점 컨텍스트
    블록을 prompt에서 통째로 생략하면 된다.

    빈도 동률은 ``L1Signature`` enum 선언 순서(=taxonomy 문서 순서)대로 정렬.
    이 순서는 결정적이라 같은 입력이면 항상 같은 prompt가 빌드된다.
    """
    if not word_results or top_k <= 0:
        return []

    counter = _signature_counter(word_results)
    if not counter:
        return []

    # ``L1Signature`` 멤버 순회를 1회만 — counter에 들어있는 알 수 없는 값(=
    # speech-worker가 미래에 새 시그니처를 추가했는데 본 dict 미반영)은 자동
    # 스킵된다. 라벨 누락 시 안전한 디폴트.
    enum_order: dict[str, int] = {sig.value: idx for idx, sig in enumerate(L1Signature)}
    candidates: list[WeakSignature] = []
    for sig_str, freq in counter.items():
        if freq < _MIN_FREQUENCY:
            continue
        try:
            sig = L1Signature(sig_str)
        except ValueError:
            continue
        label = L1_SIGNATURE_LABELS.get(sig)
        if label is None:
            # 라벨 없는 시그니처는 학습자에게 표현할 한국어가 없으므로 prompt
            # 노출에서 제외. WS3 확장 시 라벨 추가하면 자동 노출됨.
            continue
        candidates.append(
            WeakSignature(
                l1_signature=sig.value,
                label=label,
                frequency=freq,
                hint_words=DRILL_HINTS.get(sig, []),
            )
        )

    candidates.sort(key=lambda w: (-w.frequency, enum_order.get(w.l1_signature, 1 << 30)))
    return candidates[:top_k]


def display_l1(l1_code: str | None) -> str | None:
    """학습자 NationalCode → "베트남어" 같은 디스플레이 명.

    값은 ``L1`` enum 의 직렬화 값(CHINA / JAPAN / VIETNAM) 이거나, 멤버 이름
    (ZH / JA / VI) 둘 다 허용. 알 수 없으면 None — prompt에서 L1 라인 자체를
    스킵한다.
    """
    if not l1_code:
        return None
    candidate = l1_code.strip().upper()
    # 직렬화 값(CHINA/...) 매칭 시도 먼저.
    try:
        l1 = L1(candidate)
    except ValueError:
        try:
            l1 = L1[candidate]
        except KeyError:
            return None
    return L1_LANG_DISPLAY.get(l1)


__all__ = [
    "DRILL_HINTS",
    "L1_LANG_DISPLAY",
    "L1_SIGNATURE_LABELS",
    "WeakSignature",
    "display_l1",
    "extract_user_weaknesses",
]
