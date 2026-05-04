import json
from typing import Any

import redis.asyncio as aioredis

from app.config.settings import settings

_client: aioredis.Redis | None = None

_JOB_TTL_SECONDS = 3600


def get_redis() -> aioredis.Redis:
    global _client
    if _client is None:
        _client = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _client


async def set_job_result(job_id: str, result: Any) -> None:
    await get_redis().set(f"job:{job_id}", json.dumps(result, ensure_ascii=False), ex=_JOB_TTL_SECONDS)


async def get_job_result(job_id: str) -> Any:
    raw = await get_redis().get(f"job:{job_id}")
    if raw is None:
        return None
    return json.loads(raw)
