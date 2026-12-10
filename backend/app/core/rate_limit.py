"""Shared Redis auth throttling and explicit bounded local development fallback.

Transport peers only; never trust a client-supplied X-Forwarded-For.
"""
from collections import deque
from math import ceil
from threading import Lock
from time import monotonic
from hashlib import sha256
import logging
import redis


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


class RedisAuthRateLimiter:
    """Atomic fixed-window shared counter; Redis outages deny auth briefly.

    Local development without a Redis URL uses the bounded local limiter. Once
    Redis is configured, an outage never silently multiplies limits by replicas.
    Both connect/read deadlines are bounded; circuit breaker avoids retry storms.
    """
    _SCRIPT = """
local hits = redis.call('INCR', KEYS[1])
if hits == 1 or redis.call('PTTL', KEYS[1]) < 0 then
  redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
return {hits, redis.call('PTTL', KEYS[1])}
"""

    def __init__(self, url: str, *, limit: int, window_seconds: int):
        self.limit, self.window_seconds = limit, window_seconds
        self.client = redis.Redis.from_url(url, socket_connect_timeout=0.2, socket_timeout=0.2,
                                          retry_on_timeout=False, max_connections=20)
        self._unavailable_until = 0.0
        self._circuit_lock = Lock()

    def allow(self, peer: str) -> tuple[bool, int]:
        with self._circuit_lock:
            if monotonic() < self._unavailable_until:
                return False, 5
        key = "edumind:auth:v1:" + sha256(peer.encode()).hexdigest()
        try:
            hits, ttl = self.client.eval(self._SCRIPT, 1, key, self.window_seconds * 1000)
            return (True, 0) if hits <= self.limit else (False, max(1, ceil(ttl / 1000)))
        except (redis.RedisError, OSError, ValueError):
            with self._circuit_lock:
                first = monotonic() >= self._unavailable_until
                self._unavailable_until = monotonic() + 5
            if first:
                logging.getLogger("edumind.access").warning("auth_limiter_unavailable")
            return False, 5
