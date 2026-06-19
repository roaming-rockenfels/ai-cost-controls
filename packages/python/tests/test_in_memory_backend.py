"""Parity tests for InMemoryCacheBackend — mirrors tests/in-memory-backend.spec.ts."""

from __future__ import annotations

from ai_cost_controls import InMemoryCacheBackend


class _Clock:
    """Mutable millisecond clock for deterministic TTL tests."""

    def __init__(self, now: float = 1000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class TestInMemoryCacheBackend:
    async def test_returns_none_for_missing(self) -> None:
        assert await InMemoryCacheBackend().get("missing") is None

    async def test_stores_and_retrieves(self) -> None:
        backend = InMemoryCacheBackend()
        await backend.set("key1", "value1", 60_000)
        assert await backend.get("key1") == "value1"

    async def test_expires_after_ttl(self) -> None:
        clock = _Clock()
        backend = InMemoryCacheBackend(clock=clock)
        await backend.set("key1", "value1", 1000)
        clock.now += 1001  # advance past TTL
        assert await backend.get("key1") is None

    async def test_evicts_oldest_at_max_size(self) -> None:
        backend = InMemoryCacheBackend(2)
        await backend.set("a", "1", 60_000)
        await backend.set("b", "2", 60_000)
        await backend.set("c", "3", 60_000)
        assert await backend.get("a") is None  # oldest evicted
        assert await backend.get("b") == "2"
        assert await backend.get("c") == "3"

    async def test_overwrite_does_not_evict(self) -> None:
        backend = InMemoryCacheBackend(2)
        await backend.set("a", "1", 60_000)
        await backend.set("b", "2", 60_000)
        await backend.set("a", "updated", 60_000)
        assert backend.size == 2
        assert await backend.get("a") == "updated"

    async def test_clear(self) -> None:
        backend = InMemoryCacheBackend()
        await backend.set("a", "1", 60_000)
        await backend.set("b", "2", 60_000)
        backend.clear()
        assert backend.size == 0
        assert await backend.get("a") is None
