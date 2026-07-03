import redis.asyncio as aioredis
from redis.asyncio import Redis

from src.config import settings

_redis_pool: Redis | None = None

async def get_redis_pool() -> Redis:
    global _redis_pool
    if _redis_pool is None:
       _redis_pool = await aioredis.from_url(
           settings.redis_url,
           encoding="utf-8",
           decode_responses=True,
           )
    return _redis_pool

async def close_redis_pool() -> None:
    global _redis_pool
    if _redis_pool:
        await _redis_pool.aclose()
        _redis_pool = None
        

# FastAPI dependency — inject into route handlers and middleware
async def get_redis() -> Redis:
    return await get_redis_pool()