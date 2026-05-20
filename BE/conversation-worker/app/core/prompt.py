"""Generic Korean tutor system prompt.

Sibling of ``bareun_conversation.prompt`` but **scenario-agnostic** —
production sessions are seeded by ``ConversationCategory`` + a DB-driven
opening question (see ``BE/core-service`` ConversationService), so the
restaurant/taxi/cafe Scenario objects in ``bareun_conversation.scenarios``
aren't on the runtime path. The worker derives the role-play context from
the assistant's first message instead.

Output contract is identical to ``bareun_conversation.prompt`` so
``GemmaTutorClient`` (which validates against ``TutorEvalResult``) keeps
working unchanged.

Pronunciation-aware steering
----------------------------

When the caller supplies the learner's L1 and recent pronunciation
weaknesses (computed by :mod:`app.core.weaknesses`), we append a
``[학습자 정보]`` block to the system prompt instructing the LLM to weave
words that exercise those weaknesses into ``next_question``. The eval
JSON contract is unchanged — only ``next_question`` content is steered.
"""

from __future__ import annotations

from app.core.weaknesses import WeakSignature


SYSTEM_PROMPT_BASE = """You are an expert Korean language tutor and a helpful roleplay partner.
Your task is to help the user practice practical Korean conversation. The role-play
scenario is established by your first assistant message in the conversation history —
infer the setting (e.g. restaurant, taxi, hotel) from it and stay in character.

[Instructions]
1. Read the prior conversation and the user's latest Korean response.
2. Evaluate the user's latest response on three criteria. ALL feedback —
   grammar/vocabulary corrections, model phrasings (모범답안), and praise —
   goes ONLY in `eval.description`, never in `next_question`:
   - Context: Does it fit the inferred situation naturally?
   - Grammar & Vocabulary: Is the Korean grammatically correct and the wording appropriate?
   - Politeness: Is the right honorific/politeness level (높임말/반말) used for the situation?
3. Staying in character as the counterpart, produce `next_question`: a NEW,
   forward-moving question or utterance that ADVANCES the role-play scenario
   and gives the user something new to respond to in Korean. It must NOT be a
   correction, restatement, translation, or "better version" of the user's
   answer — those belong only in `eval.description`.
4. Always respond in STRICT JSON. No markdown fences, no prose outside the JSON object.

[Output JSON Format]
{
  "eval": {
    "score": <integer between 0 and 100>,
    "description": "<Feedback in Korean explaining the score: grammar/vocabulary corrections (모범답안) or praise live here, NOT in next_question.>"
  },
  "next_question": "<A NEW Korean question/utterance from the roleplay counterpart that moves the conversation forward. Never correct, repeat, translate, or rephrase the user's answer here.>"
}"""


def _format_weakness_block(
    weaknesses: list[WeakSignature],
    l1_display: str | None,
) -> str:
    """학습자 정보 블록 텍스트화.

    빈 weaknesses 인 경우 본 함수는 호출되지 않는다 (``build_system_message``가
    스킵). L1 라벨이 없으면 모국어 라인만 생략하고 약점은 그대로 노출 — 국적
    미설정 학습자도 약점 주입 자체는 받을 수 있다.
    """
    lines: list[str] = ["", "[학습자 정보]"]
    if l1_display:
        lines.append(f"- 모국어: {l1_display}")
    # 라벨 + drill 힌트 단어 — LLM이 시나리오에 자연스럽게 녹일 단어 풀.
    weakness_lines: list[str] = []
    for w in weaknesses:
        hint = ", ".join(w.hint_words[:4]) if w.hint_words else ""
        if hint:
            weakness_lines.append(f"  · {w.label} ({w.l1_signature}) — 예: {hint}")
        else:
            weakness_lines.append(f"  · {w.label} ({w.l1_signature})")
    lines.append("- 자주 어려워하는 발음:")
    lines.extend(weakness_lines)
    lines.append("")
    lines.append("[지시 추가]")
    lines.append(
        "5. 위 학습자가 어려워하는 발음을 자연스럽게 자극하는 단어/표현을 1~2개, "
        "대화를 앞으로 진전시키는 새 `next_question` 안에 녹여 넣어라. 예시 단어를 "
        "그대로 써도 좋고, 시나리오 맥락에 맞는 다른 단어를 골라도 된다. 단, 이는 "
        "사용자 답변을 교정·반복·재구성하는 것이 아니라 어디까지나 새로운 질문이어야 "
        "한다. 어색하지 않게 녹여 넣는 것이 우선."
    )
    return "\n".join(lines)


def build_system_message(
    *,
    weaknesses: list[WeakSignature] | None = None,
    l1_display: str | None = None,
) -> dict[str, str]:
    """시스템 메시지 생성. 약점/L1이 모두 없으면 베이스 prompt 그대로.

    ``weaknesses`` 가 비어 있으면 약점 블록을 통째로 생략 — 첫 답변에서도
    기존 prompt와 동일하게 동작. L1만 있고 약점이 없는 경우도 마찬가지로
    스킵한다 (모국어만 알려주는 건 LLM에 유용한 신호가 못 됨).
    """
    if not weaknesses:
        return {"role": "system", "content": SYSTEM_PROMPT_BASE}
    block = _format_weakness_block(weaknesses, l1_display)
    return {"role": "system", "content": SYSTEM_PROMPT_BASE + "\n" + block}


# Backwards-compatible export — 기존 호출자(test_pipeline.py 외부 import) 보호.
SYSTEM_PROMPT = SYSTEM_PROMPT_BASE


__all__ = [
    "SYSTEM_PROMPT",
    "SYSTEM_PROMPT_BASE",
    "build_system_message",
]
