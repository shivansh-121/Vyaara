"""Redis-backed rate limiting with a development/test in-memory fallback."""

import threading
import time
from collections import defaultdict

from fastapi import HTTPException, status
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

_memory_counts: dict[str, list[float]] = defaultdict(list)
_memory_lock = threading.Lock()


def enforce_rate_limit(*, key: str, limit: int, window_seconds: int) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled or settings.environment == "test":
        return
    now = time.monotonic()

    if settings.environment in {"development", "test"}:
        with _memory_lock:
            cutoff = now - window_seconds
            timestamps = [value for value in _memory_counts[key] if value > cutoff]
            if len(timestamps) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail={"code": "RATE_LIMITED", "message": "Too many requests. Please try again later."},
                )
            timestamps.append(now)
            _memory_counts[key] = timestamps
        return

    redis = Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=2)
    redis_key = f"vyaara:rate:{key}"
    try:
        count = redis.incr(redis_key)
        if count == 1:
            redis.expire(redis_key, window_seconds)
    except RedisError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "RATE_LIMITER_UNAVAILABLE", "message": "Security rate limiter is unavailable."},
        ) from exc

    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "RATE_LIMITED", "message": "Too many requests. Please try again later."},
        )
