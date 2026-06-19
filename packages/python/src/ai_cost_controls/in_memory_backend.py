"""Zero-dependency in-memory cache backend.

Suitable for single-process deployments. For multi-process or serverless, supply
a Redis/KV :class:`~ai_cost_controls.interfaces.CacheBackend` instead. Mirrors the
TypeScript ``InMemoryCacheBackend`` (TTL expiry + oldest-entry eviction).
"""

from __future__ import annotations

import time
from collections.abc import Callable


def _now_ms() -> float:
    """Monotonic clock in milliseconds (immune to wall-clock jumps)."""
    return time.monotonic() * 1000.0


class InMemoryCacheBackend:
    """In-memory TTL cache with bounded size (oldest-insertion eviction)."""

    def __init__(self, max_size: int = 10_000, *, clock: Callable[[], float] = _now_ms) -> None:
        # key -> (value, expires_at_ms). dict preserves insertion order, which is
        # what the eviction policy relies on.
        self._store: dict[str, tuple[str, float]] = {}
        self._max_size = max_size
        self._clock = clock

    async def get(self, key: str) -> str | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        value, expires_at = entry
        if expires_at <= self._clock():
            del self._store[key]
            return None
        return value

    async def set(self, key: str, value: str, ttl_ms: int) -> None:
        # Evict the oldest entry if at capacity and this is a new key.
        if len(self._store) >= self._max_size and key not in self._store:
            oldest = next(iter(self._store))
            del self._store[oldest]
        # Reassigning an existing key keeps its insertion position (no eviction).
        self._store[key] = (value, self._clock() + ttl_ms)

    @property
    def size(self) -> int:
        """Number of entries currently stored (including not-yet-evicted expired)."""
        return len(self._store)

    def clear(self) -> None:
        """Remove all entries."""
        self._store.clear()
