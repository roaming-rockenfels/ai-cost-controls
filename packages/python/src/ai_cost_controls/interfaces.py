"""Core types for ai-cost-controls (Python).

Mirrors the TypeScript package's surface (``packages/typescript``): a pluggable
async cache backend, a config dataclass with defaults, and a minimal logger
protocol. Names are idiomatic Python (snake_case); semantics match the TS side.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@runtime_checkable
class CacheBackend(Protocol):
    """Pluggable async cache backend.

    Implement against redis.asyncio, an async KV client, etc. Used for the
    response cache *and* the token-usage counters, so both work across processes
    when a shared backend is supplied. ``ttl_ms`` is the entry lifetime in
    milliseconds.
    """

    async def get(self, key: str) -> str | None: ...

    async def set(self, key: str, value: str, ttl_ms: int) -> None: ...


@runtime_checkable
class Logger(Protocol):
    """Minimal logger — a stdlib ``logging.Logger`` satisfies this directly."""

    def debug(self, msg: str) -> None: ...

    def warning(self, msg: str) -> None: ...


@dataclass(frozen=True)
class CostControlsConfig:
    """Cost-control ceilings. Matches the TS ``CostControlsConfig`` defaults."""

    rate_limit_per_minute: int = 20
    cache_ttl_seconds: int = 300
    daily_token_budget: int = 100_000
    monthly_token_budget: int = 2_000_000


#: Default configuration values (equivalent to the TS ``DEFAULT_CONFIG``).
DEFAULT_CONFIG = CostControlsConfig()

#: A partial set of config overrides (field name -> value).
ConfigOverrides = Mapping[str, int]

#: Async loader returning dynamic config overrides (e.g. from a database).
ConfigLoader = Callable[[], Awaitable[ConfigOverrides]]
