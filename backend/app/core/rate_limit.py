from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque, Dict

from fastapi import HTTPException, status


@dataclass
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after_seconds: int


class InMemoryRateLimiter:
    """Sliding-window rate limiter for single-node/dev deployments.

    Production deployments should configure Redis (REDIS_URL) so limits are shared across workers.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_seconds: int) -> RateLimitResult:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - dq[0])))
                return RateLimitResult(allowed=False, remaining=0, retry_after_seconds=retry_after)
            dq.append(now)
            return RateLimitResult(allowed=True, remaining=max_requests - len(dq), retry_after_seconds=0)

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._buckets.clear()
            else:
                self._buckets.pop(key, None)


rate_limiter = InMemoryRateLimiter()


def enforce_rate_limit(key: str, max_requests: int, window_seconds: int, message: str | None = None) -> None:
    result = rate_limiter.check(key=key, max_requests=max_requests, window_seconds=window_seconds)
    if not result.allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=message or "Too many requests. Please wait before trying again.",
            headers={"Retry-After": str(result.retry_after_seconds)},
        )
