from __future__ import annotations

import asyncio
import hashlib
import time
from collections import deque
from typing import Awaitable, Callable


class RateLimiter:
    """Sliding-window limit for one TMS key.

    Background calls (polling) may not use the last `reserve` slots of a window,
    so a customer's write never waits behind the poller.
    """

    def __init__(
        self,
        limit: int = 30,
        period: float = 60.0,
        reserve: int = 10,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        if not 0 <= reserve < limit:
            raise ValueError("reserve must be at least 0 and below limit")
        self.limit, self.period, self.reserve = limit, period, reserve
        self._clock, self._sleep = clock, sleep
        self._sent: deque[float] = deque()
        self._paused_until = 0.0

    async def acquire(self, background: bool = False) -> None:
        cap = self.limit - (self.reserve if background else 0)
        while True:
            now = self._clock()
            while self._sent and self._sent[0] <= now - self.period:
                self._sent.popleft()
            wait = self._paused_until - now
            if len(self._sent) >= cap:
                wait = max(wait, self._sent[len(self._sent) - cap] + self.period - now)
            if wait <= 0:
                self._sent.append(now)
                return
            await self._sleep(wait)

    def pause(self, seconds: float) -> None:
        """Hold every caller on this key, after the TMS answers 429."""
        self._paused_until = max(self._paused_until, self._clock() + seconds)


_limiters: dict[str, RateLimiter] = {}


def limiter_for(base_url: str, api_key: str, limit: int = 30) -> RateLimiter:
    """One limiter per key in this process, however many clients use that key."""
    digest = hashlib.sha256(f"{base_url}|{api_key}".encode()).hexdigest()
    return _limiters.setdefault(digest, RateLimiter(limit=limit))
