"""Korean conversation tutor — Gemma 4 driven roleplay with per-turn evaluation.

Public API:

    from bareun_conversation import (
        SCENARIOS,
        GemmaTutorClient,
        Scenario,
        TutorEvalResult,
        TutorParseError,
        TutorSession,
        TutorState,
        TutorTurn,
        build_system_prompt,
    )

Typical use::

    client = GemmaTutorClient(base_url="http://127.0.0.1:8000",
                              model="gemma-4-e4b-gguf")
    session = TutorSession(SCENARIOS["restaurant"], client)
    print("Tutor:", session.opening())
    result = session.user_turn("두 명이요.")
    print(result.score, result.description, result.next_question)
"""

from .client import GemmaTutorClient, TutorParseError
from .prompt import SYSTEM_PROMPT_TEMPLATE, build_system_prompt
from .scenarios import SCENARIOS
from .schemas import Scenario, TutorEvalResult, TutorState, TutorTurn
from .session import TutorSession

__all__ = [
    "SCENARIOS",
    "SYSTEM_PROMPT_TEMPLATE",
    "GemmaTutorClient",
    "Scenario",
    "TutorEvalResult",
    "TutorParseError",
    "TutorSession",
    "TutorState",
    "TutorTurn",
    "build_system_prompt",
]
