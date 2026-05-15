"""Async Redis client + JSON helpers.

WS4 — 호출자(consumer/pronunciation_service)가 이미 Pydantic
``model_dump(mode="json", exclude_none=True)``로 정규화된 dict를 넘기므로
여기서는 그대로 ``json.dumps``하면 phonemeResults/notice/recognized_text 등
WS0 신규 필드가 그대로 보존된다. 한글 메시지 가독성을 위해 ``ensure_ascii=False``
유지.
"""

import json
from typing import Any

import redis.asyncio as aioredis

from app.config.settings import settings

_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    global _client
    if _client is None:
        _client = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _client


async def set_job_result(job_id: str, result: Any) -> None:
    await set_json(f"job:{job_id}", result)


async def set_json(key: str, value: Any, ttl_seconds: int | None = None) -> None:
    await get_redis().set(
        key,
        json.dumps(value, ensure_ascii=False),
        ex=settings.redis_ttl_seconds if ttl_seconds is None else ttl_seconds,
    )


async def get_job_result(job_id: str) -> Any:
    raw = await get_redis().get(f"job:{job_id}")
    if raw is None:
        return None
    return json.loads(raw)
