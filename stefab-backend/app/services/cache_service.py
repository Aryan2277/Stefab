"""Redis/in-memory caching with mandatory data-version namespacing.

Every key is written as ``{CACHE_PREFIX}:v{data_version}:{name}``.  Because the
data version is read from PostgreSQL on each cache access, a worker never
serves data older than its own last committed import.
"""

import json
import threading
import time
from typing import Any, Optional

from loguru import logger

from app.config import settings

_memory_cache = {}
_memory_lock = threading.Lock()

_redis_client = None
try:
    import redis

    _redis_client = redis.Redis.from_url(
        settings.REDIS_URL, decode_responses=True, socket_timeout=2
    )
    _redis_client.ping()
    logger.info("Connected to Redis for forecast caching.")
except Exception as e:
    logger.warning(f"Redis not available ({e}). Using in-memory caching fallback.")
    _redis_client = None


def build_cache_key(data_version: int, *parts: Any) -> str:
    """Return a cache key that is unique for the current data version."""
    suffix = ":".join(str(part) for part in parts)
    return f"{settings.CACHE_PREFIX}:v{int(data_version)}:{suffix}"


def is_redis_healthy() -> bool:
    """Check Redis health status."""
    if _redis_client is None:
        return False
    try:
        return bool(_redis_client.ping())
    except Exception:
        return False


def get_cache(key: str) -> Optional[Any]:
    """Retrieve value from Redis or in-memory fallback."""
    if _redis_client:
        try:
            val = _redis_client.get(key)
            if val:
                return json.loads(val)
        except Exception as e:
            logger.warning(f"Redis get error: {e}")

    with _memory_lock:
        entry = _memory_cache.get(key)
        if entry:
            val, expiry = entry
            if time.time() < expiry:
                return val
            _memory_cache.pop(key, None)
    return None


def set_cache(key: str, data: Any, ttl_seconds: Optional[int] = None) -> None:
    """Store value in Redis or in-memory fallback with TTL."""
    ttl = ttl_seconds or settings.FORECAST_CACHE_TTL_SECONDS
    # default=str converts datetime/date values to ISO strings
    json_data = json.dumps(data, default=str)

    if _redis_client:
        try:
            _redis_client.setex(key, ttl, json_data)
            return
        except Exception as e:
            logger.warning(f"Redis set error: {e}")

    with _memory_lock:
        _memory_cache[key] = (data, time.time() + ttl)


def delete_cache(key: str) -> None:
    if _redis_client:
        try:
            _redis_client.delete(key)
        except Exception as e:
            logger.warning(f"Redis delete error: {e}")
    with _memory_lock:
        _memory_cache.pop(key, None)


def _scan_redis_keys(pattern: str):
    """Iterate keys without blocking Redis with KEYS."""
    if not _redis_client:
        return
    try:
        for key in _redis_client.scan_iter(match=pattern, count=500):
            yield key
    except Exception as e:
        logger.warning(f"Redis scan error: {e}")


def invalidate_cache_pattern(pattern: str) -> int:
    """Delete keys matching a FULL pattern (including the cache prefix)."""
    deleted = 0
    if _redis_client:
        try:
            batch = []
            for key in _scan_redis_keys(pattern):
                batch.append(key)
                if len(batch) >= 500:
                    deleted += _redis_client.delete(*batch)
                    batch = []
            if batch:
                deleted += _redis_client.delete(*batch)
        except Exception as e:
            logger.warning(f"Redis delete pattern error: {e}")

    with _memory_lock:
        import fnmatch

        for key in [k for k in _memory_cache if fnmatch.fnmatch(k, pattern)]:
            _memory_cache.pop(key, None)
    return deleted


def invalidate_all_cache() -> int:
    """Delete every application cache key (used after imports/manual edits).

    Only keys under CACHE_PREFIX are touched, so a shared Redis instance is
    never flushed wholesale.
    """
    return invalidate_cache_pattern(f"{settings.CACHE_PREFIX}:*")


def flush_all_cache() -> int:
    """Backwards-compatible alias for invalidate_all_cache()."""
    return invalidate_all_cache()
