"""Stateful tutor session: holds the OpenAI message history and exposes
`opening()` and `user_turn()`."""

from __future__ import annotations

import json
import uuid

from .client import GemmaTutorClient
from .prompt import build_system_prompt
from .schemas import Scenario, TutorEvalResult, TutorState, TutorTurn


class TutorSession:
    """One conversation. Not thread-safe; one session per user."""

    def __init__(self, scenario: Scenario, client: GemmaTutorClient) -> None:
        self.scenario = scenario
        self.client = client
        self.state = TutorState(
            session_id=str(uuid.uuid4()),
            scenario=scenario,
            messages=[
                {"role": "system", "content": build_system_prompt(scenario)},
            ],
        )
        self._opened = False

    def opening(self) -> str:
        """Return the scenario's opening question. No LLM call.

        Seeds the message history with an assistant turn carrying the opening as
        the same JSON envelope subsequent turns use, so the model sees a
        consistent on-the-wire format from turn 1 onward.
        """
        if self._opened:
            return self.scenario.opening_question
        opening_envelope = json.dumps(
            {
                "eval": {"score": 0, "description": ""},
                "next_question": self.scenario.opening_question,
            },
            ensure_ascii=False,
        )
        self.state.messages.append({"role": "assistant", "content": opening_envelope})
        self._opened = True
        return self.scenario.opening_question

    def user_turn(self, user_text: str) -> TutorEvalResult:
        """Append a user turn, call the model, store assistant raw JSON, return parsed result."""
        if not self._opened:
            self.opening()
        self.state.messages.append({"role": "user", "content": user_text})
        raw, result = self.client.complete(self.state.messages)
        self.state.messages.append({"role": "assistant", "content": raw})
        self.state.turns.append(TutorTurn(user_text=user_text, result=result))
        return result
