"""Per-key rate limit: at most `limit` requests in any sliding `window` seconds."""

import time
from collections import defaultdict, deque
from collections.abc import Callable


class RateLimiter:
    """In memory, so it resets on restart and is per process. Fine for one gateway."""

    def __init__(
        self,
        limit: int,
        window: float = 60,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = limit
        self.window = window
        self.clock = clock
        self._hits: defaultdict[int, deque[float]] = defaultdict(deque)

    def check(self, key_id: int) -> int | None:
        """Count a request. Return None if allowed, else seconds until one would be."""
        if self.limit <= 0:  # 0 turns the limit off
            return None
        now = self.clock()
        hits = self._hits[key_id]
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return max(1, int(hits[0] + self.window - now) + 1)
        hits.append(now)
        return None
