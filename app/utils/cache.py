"""
utils/cache.py — Redis caching helpers.

Simple key-value caching with TTL.
Cache key format: logs:{filter_hash} or summary:{filter_hash}
"""

import json
import hashlib
import redis.asyncio as aioredis
from typing import Any, Optional
from app.config import settings


# Single Redis client — reused across requests
_redis_client: Optional[aioredis.Redis] = None


async def get_redis() -> aioredis.Redis:
    """Returns (or creates) the shared Redis client."""
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis_client


async def close_redis():
    """Close Redis connection on app shutdown."""
    global _redis_client
    if _redis_client:
        await _redis_client.close()
        _redis_client = None


def make_cache_key(prefix: str, **kwargs) -> str:
    """
    Build a deterministic cache key from prefix + filter params.

    Example:
        make_cache_key("logs", level="ERROR", page=1)
        → "logs:a3f91b2c..."
    """
    # Sort kwargs for consistent key regardless of argument order
    params_str = json.dumps(kwargs, sort_keys=True, default=str)
    params_hash = hashlib.md5(params_str.encode()).hexdigest()[:12]
    return f"{prefix}:{params_hash}"


async def cache_get(key: str) -> Optional[Any]:
    """
    Retrieve a value from cache.
    Returns None on cache miss or Redis error.
    """
    try:
        redis = await get_redis()
        value = await redis.get(key)
        if value:
            return json.loads(value)
        return None
    except Exception:
        # Never let cache failure break the request
        return None


async def cache_set(key: str, value: Any, ttl: int = None) -> bool:
    """
    Store a value in cache with TTL.
    Returns True on success, False on failure.
    """
    try:
        redis = await get_redis()
        ttl = ttl or settings.redis_ttl
        await redis.setex(key, ttl, json.dumps(value, default=str))
        return True
    except Exception:
        return False


async def cache_delete_pattern(pattern: str) -> int:
    """
    Delete all keys matching a pattern.
    Use after writes to invalidate stale caches.
    Returns count of deleted keys.
    """
    try:
        redis = await get_redis()
        keys = await redis.keys(pattern)
        if keys:
            return await redis.delete(*keys)
        return 0
    except Exception:
        return 0
