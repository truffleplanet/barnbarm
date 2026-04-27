from functools import lru_cache

from g2pk2 import G2p

from app.models.speech import PronunciationResult, ScriptRefineResult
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
