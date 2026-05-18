"""Conversation pipeline — system prompt + history → tutor JSON.

Reuses ``bareun_conversation.GemmaTutorClient`` for the OpenAI-compatible
HTTP call + JSON-mode + one-shot retry on parse failure. That client
points at our in-Pod llama-server (127.0.0.1).

We intentionally do NOT use ``TutorSession`` from ``bareun_conversation``:
session/turn state lives in Redis (managed by core-service + ai-service),
so this worker is stateless — every Kafka message is a fresh call with
the history the producer hands us.
"""

from __future__ import annotations

import asyncio
import time

from bareun_conversation import GemmaTutorClient, TutorParseError

from app.common.logging import get_logger
from app.config.settings import settings
from app.core.models import ConversationRequest, ConversationResponse, TutorEvaluation
from app.core.prompt import build_system_message
from app.core.weaknesses import display_l1, extract_user_weaknesses

logger = get_logger(__name__)


_client: GemmaTutorClient | None = None


def _get_client() -> GemmaTutorClient:
    """Lazily build the OpenAI client. vllm must be ready before the
    first call — the lifespan in ``main.py`` guarantees that."""
    global _client
    if _client is None:
        base_url = f"http://{settings.vllm_server_host}:{settings.vllm_server_port}"
        _client = GemmaTutorClient(
            base_url=base_url,
            model=settings.vllm_served_model_name,
            temperature=settings.tutor_temperature,
            max_tokens=settings.tutor_max_tokens,
        )
        logger.info(
            "tutor.client_bound",
            extra={
                "baseUrl": base_url,
                "model": settings.vllm_served_model_name,
            },
        )
    return _client


def _build_messages(req: ConversationRequest) -> list[dict]:
    """Prepend our system prompt and append the user's latest turn.

    The incoming ``req.messages`` is the Redis-stored history (asst opening
    + prior turns), still WITHOUT a system message — core-service doesn't
    write one. The userText is appended here rather than relying on the
    producer including it in messages, matching how
    ``BE/ai-service`` publishes today (messages = history, userText separate).

    Weakness injection: when ``req.priorWordResults`` carries the latest
    speech-worker analysis, we aggregate the L1-signature frequencies
    (``extract_user_weaknesses``) and weave the top 1~2 into the system
    prompt as a [학습자 정보] block. Empty / None ⇒ baseline prompt with
    no behavioral change — first answers and L1-less learners flow through
    identically to the pre-injection path.
    """
    history = [m.model_dump() for m in req.messages]
    weaknesses = extract_user_weaknesses(req.priorWordResults)
    l1_display = display_l1(req.l1)
    system_msg = build_system_message(weaknesses=weaknesses, l1_display=l1_display)
    if weaknesses:
        logger.info(
            "tutor.weakness_injected",
            extra={
                "sessionId": req.sessionId,
                "jobId": req.jobId,
                "weaknessCount": len(weaknesses),
                "topSignature": weaknesses[0].l1_signature,
                "topLabel": weaknesses[0].label,
                "topFrequency": weaknesses[0].frequency,
                "l1": req.l1,
            },
        )
    return [system_msg, *history, {"role": "user", "content": req.userText}]


def _grade_for(score: int) -> str:
    """Score → 등급. mock-ai-worker의 임계값 그대로
    (``BE/mock-ai-worker/app/workers/conversation_worker.py::_grade_for``)."""
    if score >= 90:
        return "우수"
    if score >= 70:
        return "좋음"
    if score >= 50:
        return "중간"
    return "나쁨"


async def process_conversation_request(req: ConversationRequest) -> ConversationResponse:
    """Run the tutor once. Off-loads the blocking HTTP call to a thread so
    the asyncio event loop keeps draining Kafka while inference runs."""
    messages = _build_messages(req)
    client = _get_client()

    started = time.perf_counter()

    def _run() -> tuple[str, object]:
        return client.complete(messages)

    _raw, parsed = await asyncio.to_thread(_run)
    elapsed_ms = round((time.perf_counter() - started) * 1000.0)
    logger.info(
        "tutor.complete_ok",
        extra={
            "latencyMs": elapsed_ms,
            "messageCount": len(messages),
            "userTextChars": len(req.userText),
            "score": parsed.score,
        },
    )

    # bareun_conversation.TutorEvalResult.description → mock contract의 `feedback`로 리네임.
    # `grade`는 score에서 파생 (LLM이 별도로 등급을 내지 않음).
    return ConversationResponse(
        jobId=req.jobId,
        contextEvaluation=TutorEvaluation(
            score=parsed.score,
            grade=_grade_for(parsed.score),
            feedback=parsed.description,
        ),
        nextQuestion=parsed.next_question,
    )


__all__ = ["TutorParseError", "process_conversation_request"]
