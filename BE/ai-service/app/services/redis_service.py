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
