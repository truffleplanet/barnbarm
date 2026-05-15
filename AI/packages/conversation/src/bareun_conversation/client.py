"""Thin wrapper over an OpenAI-compatible chat completions endpoint that forces
strict JSON output and validates it against `TutorEvalResult`."""

from __future__ import annotations

import json
import re

from bareun_common.logging_util import get_logger
from openai import OpenAI
from pydantic import ValidationError

from .schemas import TutorEvalResult

logger = get_logger(__name__)


class TutorParseError(RuntimeError):
    """Raised when the model's response cannot be parsed into a TutorEvalResult
    after a single retry."""


_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)
_RETRY_REMINDER = {
    "role": "system",
    "content": (
        "Your previous response was not valid JSON. Reply with ONLY the JSON "
        "object matching the [Output JSON Format] schema. No markdown, no prose."
    ),
}


def _strip_fences(raw: str) -> str:
    return _FENCE_RE.sub("", raw).strip()


def _parse(raw: str) -> TutorEvalResult:
    cleaned = _strip_fences(raw)
    payload = json.loads(cleaned)
    eval_block = payload.get("eval") or {}
    return TutorEvalResult(
        score=int(eval_block.get("score", 0)),
        description=str(eval_block.get("description", "")),
        next_question=str(payload.get("next_question", "")),
    )


class GemmaTutorClient:
    """OpenAI-compatible chat client with JSON-mode + one-shot retry on parse failure."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        model: str = "gemma-4-e4b",
        api_key: str = "sk-noop",
        temperature: float = 0.7,
        max_tokens: int = 512,
    ) -> None:
        # base_url must point at the server root; OpenAI SDK appends "/v1/...".
        self.client = OpenAI(base_url=f"{base_url.rstrip('/')}/v1", api_key=api_key)
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens

    def complete(self, messages: list[dict]) -> tuple[str, TutorEvalResult]:
        """Send `messages`, return `(raw_assistant_string, parsed)`.

        Retries once with a JSON-only reminder if the first response fails to
        parse or violates the schema.
        """
        raw = self._request(messages)
        try:
            return raw, _parse(raw)
        except (json.JSONDecodeError, ValidationError, ValueError, TypeError) as e:
            # parse failure on first response → retry with JSON-only reminder.
            # Log WARN so the retry rate is observable.
            logger.warning(
                "tutor.complete first parse failed — retrying with JSON reminder",
                exc_info=True,
                extra={
                    "model": self.model,
                    "error_type": type(e).__name__,
                    "raw_length": len(raw),
                },
            )

        retry_messages = [*messages, _RETRY_REMINDER]
        raw = self._request(retry_messages)
        try:
            return raw, _parse(raw)
        except (json.JSONDecodeError, ValidationError, ValueError, TypeError) as e:
            logger.error(
                "tutor.complete parse failed after retry",
                exc_info=True,
                extra={
                    "model": self.model,
                    "error_type": type(e).__name__,
                    "raw_length": len(raw),
                },
            )
            raise TutorParseError(f"failed to parse tutor response after retry: {raw!r}") from e

    def _request(self, messages: list[dict]) -> str:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            response_format={"type": "json_object"},
        )
        return resp.choices[0].message.content or ""
