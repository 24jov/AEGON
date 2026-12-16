from __future__ import annotations

import asyncio
import math
import time
from collections import deque
from dataclasses import dataclass


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    reset_at: int
    retry_after: int


class InMemoryRateLimiter:
    """Per-process sliding-window limiter.

    Replace with Redis + a Lua token bucket for horizontally scaled
    deployments. The interface intentionally returns all response-header data
    so the swap does not affect endpoint code.
    """

    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()

    async def hit(self, key: str, limit: int) -> RateLimitDecision:
        now = time.time()
        window_start = now - self.window_seconds
        async with self._lock:
            events = self._events.setdefault(key, deque())
            while events and events[0] <= window_start:
                events.popleft()

            if len(events) >= limit:
                oldest = events[0]
                reset_at = int(math.ceil(oldest + self.window_seconds))
                retry_after = max(1, int(math.ceil(reset_at - now)))
                return RateLimitDecision(
                    allowed=False,
                    limit=limit,
                    remaining=0,
                    reset_at=reset_at,
                    retry_after=retry_after,
                )

            events.append(now)
            reset_at = int(math.ceil(now + self.window_seconds))
            return RateLimitDecision(
                allowed=True,
                limit=limit,
                remaining=max(0, limit - len(events)),
                reset_at=reset_at,
                retry_after=0,
            )
