import json
from functools import lru_cache

from g2pk2 import G2p

from app.models.speech import PronunciationResult, ScriptRefineResult, WordFeedback, WordPronunciationResult
from app.services.google_genai_client import generate_text

_SPELL_CHECK_SYSTEM_INSTRUCTION = (
    "당신은 한국어 맞춤법 교정 전문가입니다. "
    "입력된 텍스트의 오탈자와 띄어쓰기를 교정하여 교정된 텍스트만 반환하세요. "
    "설명이나 추가 텍스트 없이 교정된 텍스트만 출력하세요."
)

async def refine_script(input_text: str) -> ScriptRefineResult:
    processed = await generate_text(
        prompt=input_text,
        system_instruction=_SPELL_CHECK_SYSTEM_INSTRUCTION,
        temperature=0.1,
    )
    return ScriptRefineResult(original=input_text, processed=processed.strip())

@lru_cache(maxsize=1)
def _get_g2p() -> G2p:
    return G2p()


def get_pronunciation(input_text: str) -> PronunciationResult:
    g2p = _get_g2p()
    pronunciation = g2p(input_text)
    return PronunciationResult(original=input_text, pronunciation=pronunciation)


_PRONUNCIATION_FEEDBACK_INSTRUCTION = (
    "당신은 한국어 발음 교정 전문가입니다. "
    "원문 어절, 표준발음, 사용자 발음의 차이를 분석하여 발음 오류 유형과 피드백을 JSON 배열로만 반환하세요. "
    "형식: [{\"type\": \"발음 규칙명 (예: 연음, 경음화, 비음화, 구개음화 등)\", \"content\": \"구체적인 피드백\"}] "
    "발음이 올바르면 [] 반환. 설명 없이 JSON만 출력하세요."
)


async def _generate_word_feedback(original: str, std_pron: str, user_pron: str) -> list[WordFeedback]:
    prompt = f"원문: {original}\n표준발음: {std_pron}\n사용자발음: {user_pron}"
    try:
        response = await generate_text(
            prompt=prompt,
            system_instruction=_PRONUNCIATION_FEEDBACK_INSTRUCTION,
            temperature=0.3,
        )
        raw = response.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return [WordFeedback(**item) for item in json.loads(raw)]
    except Exception:
        return []


async def evaluate_pronunciation(input_text: str, user_text: str) -> list[WordPronunciationResult]:
    g2p = _get_g2p()
    input_words = input_text.split()
    user_words = user_text.split()

    results = []
    for i, word in enumerate(input_words):
        std_pron = g2p(word)
        user_word = user_words[i] if i < len(user_words) else ""
        user_pron = g2p(user_word) if user_word else ""
        is_correct = std_pron == user_pron
        feedback = await _generate_word_feedback(word, std_pron, user_pron) if not is_correct else []
        results.append(WordPronunciationResult(
            original=word,
            standardPronunciation=std_pron,
            userPronunciation=user_pron,
            isCorrect=is_correct,
            feedback=feedback,
        ))
    return results
