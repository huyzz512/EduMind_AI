"""Step 11: bounded, process-local rate limiter for MVP login/register endpoints.

For production with multiple workers/replicas, use a shared store or ingress rate limiter.
This code never trusts X-Forwarded-For from a client.
"""
from collections import deque
from math import ceil
from threading import Lock
from time import monotonic


class LocalAuthRateLimiter:
    def __init__(self, *, limit: int = 30, window_seconds: int = 60, max_clients: int = 10000):
        if limit < 1 or window_seconds < 1 or max_clients < 1:
            raise ValueError("Rate limiter settings must be positive")
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_clients = max_clients
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()

    def allow(self, peer: str, *, now: float | None = None) -> tuple[bool, int]:
        if now is None:
            now = monotonic()
        with self._lock:
            # Fast path: only touch this client. Never scan all clients on every request.
            queue = self._hits.get(peer)
            if queue is not None:
                while queue and now - queue[0] >= self.window_seconds:
                    queue.popleft()
                if not queue:
                    del self._hits[peer]
                    queue = None

            # If at capacity, reclaim expired entries before rejecting new clients.
            if queue is None and len(self._hits) >= self.max_clients:
                for key in list(self._hits):
                    old = self._hits[key]
                    while old and now - old[0] >= self.window_seconds:
                        old.popleft()
                    if not old:
                        del self._hits[key]
                if len(self._hits) >= self.max_clients:
                    return False, self.window_seconds

            if queue is None:
                queue = deque()
                self._hits[peer] = queue
            if len(queue) >= self.limit:
                retry_seconds = max(1, ceil(self.window_seconds - (now - queue[0])))
                return False, retry_seconds
            queue.append(now)
            return True, 0
