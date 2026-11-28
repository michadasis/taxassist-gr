"""A small rate limiter: at most N requests per client in a sliding window of 60 seconds.

It protects the LLM API key of the public demo from someone sending thousands of questions.
The counts live in the memory of one process, so with several server instances each one counts
on its own. A shared store like Redis would make the limit global; for a demo this is enough.
"""

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, per_minute: int, window: float = 60.0):
        self.per_minute = per_minute
        self.window = window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, client: str, now: float | None = None) -> bool:
        """True if this client may make another request now. per_minute = 0 means no limit."""
        if self.per_minute <= 0:
            return True
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[client]
            while hits and now - hits[0] >= self.window:  # forget requests older than the window
                hits.popleft()
            if len(hits) >= self.per_minute:
                return False
            hits.append(now)
            return True
