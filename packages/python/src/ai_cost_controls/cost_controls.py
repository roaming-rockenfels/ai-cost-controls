"""Framework-agnostic AI cost controls (Python).

Rate limiting, response caching, and token-budget tracking with a pluggable
async cache backend. A faithful port of the TypeScript ``CostControls`` — same
semantics, key formats, and budget/TTL behavior.

Design notes (matching the TS side):
* The rate limiter is **always local** (an in-process sliding window), never
  backed by the cache backend — it's a hot path and per-instance is acceptable.
* The response cache and token-usage counters go through the ``CacheBackend``,
  so they work across processes when a shared backend (e.g. Redis) is supplied.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import replace
from datetime import datetime, timezone
from typing import Literal

from .in_memory_backend import InMemoryCacheBackend
from .interfaces import (
    DEFAULT_CONFIG,
    CacheBackend,
    ConfigLoader,
    ConfigOverrides,
    CostControlsConfig,
    Logger,
)

_RATE_LIMIT_WINDOW_MS = 60_000.0


class _NoopLogger:
    def debug(self, msg: str) -> None:
        del msg

    def warning(self, msg: str) -> None:
        del msg


class CostControls:
    """Per-client rate limiting, response caching, and token budgets.

    Args:
        config: Static config overrides merged over :data:`DEFAULT_CONFIG`.
        cache_backend: Cache backend; defaults to :class:`InMemoryCacheBackend`.
        config_loader: Optional async loader for dynamic overrides (e.g. from a
            database), applied on top of the static config on each operation.
        logger: Optional logger; a stdlib ``logging.Logger`` works directly.
    """

    def __init__(
        self,
        *,
        config: ConfigOverrides | None = None,
        cache_backend: CacheBackend | None = None,
        config_loader: ConfigLoader | None = None,
        logger: Logger | None = None,
    ) -> None:
        self._backend: CacheBackend = cache_backend or InMemoryCacheBackend()
        self._config_loader = config_loader
        self._logger: Logger = logger or _NoopLogger()
        self._static_config = replace(DEFAULT_CONFIG, **dict(config or {}))
        # In-memory rate-limit store (always local — see module docstring).
        self._rate_limits: dict[str, list[float]] = {}

    async def get_config(self) -> CostControlsConfig:
        """Resolve config: static defaults merged with the loader result, if any."""
        if self._config_loader is None:
            return self._static_config
        dynamic = await self._config_loader()
        return replace(self._static_config, **dict(dynamic))

    async def check_rate_limit(self, user_id: str) -> bool:
        """Check + record one request in the rolling 60s window.

        Returns ``True`` if allowed, ``False`` if the per-minute cap is hit.
        """
        config = await self.get_config()
        now = time.monotonic() * 1000.0
        recent = [
            ts for ts in self._rate_limits.get(user_id, []) if now - ts < _RATE_LIMIT_WINDOW_MS
        ]
        if len(recent) >= config.rate_limit_per_minute:
            self._rate_limits[user_id] = recent
            return False
        recent.append(now)
        self._rate_limits[user_id] = recent
        return True

    async def get_cached_response(self, user_id: str, message: str) -> str | None:
        """Return a cached response for an identical (normalized) query, if any."""
        key = self._cache_key(user_id, message)
        try:
            cached = await self._backend.get(key)
        except Exception as exc:  # noqa: BLE001 - degrade gracefully on backend failure
            self._logger.warning(f"Cache read failed: {exc}")
            return None
        if cached:
            self._logger.debug(f"Cache hit for user {user_id}")
            return cached
        return None

    async def cache_response(self, user_id: str, message: str, response: str) -> None:
        """Store a response for future identical queries (best-effort)."""
        config = await self.get_config()
        key = self._cache_key(user_id, message)
        try:
            await self._backend.set(key, response, config.cache_ttl_seconds * 1000)
        except Exception as exc:  # noqa: BLE001 - cache writes must never break the call
            self._logger.warning(f"Cache write failed: {exc}")

    async def track_token_usage(self, user_id: str, input_tokens: int, output_tokens: int) -> bool:
        """Record token usage against the daily + monthly budgets.

        Returns ``False`` (without recording) if either budget would be exceeded.
        """
        config = await self.get_config()
        daily_key = self._token_key(user_id, "daily")
        monthly_key = self._token_key(user_id, "monthly")
        total = input_tokens + output_tokens

        daily_usage = 0
        monthly_usage = 0
        try:
            daily_raw = await self._backend.get(daily_key)
            monthly_raw = await self._backend.get(monthly_key)
            daily_usage = int(daily_raw) if daily_raw else 0
            monthly_usage = int(monthly_raw) if monthly_raw else 0
        except Exception as exc:  # noqa: BLE001 - treat unreadable counters as zero
            self._logger.warning(f"Token usage read failed: {exc}")

        if daily_usage + total > config.daily_token_budget:
            self._logger.warning(f"Daily token budget exceeded for user {user_id}")
            return False
        if monthly_usage + total > config.monthly_token_budget:
            self._logger.warning(f"Monthly token budget exceeded for user {user_id}")
            return False

        try:
            await self._backend.set(daily_key, str(daily_usage + total), _ms_until_end_of_day())
            await self._backend.set(
                monthly_key, str(monthly_usage + total), _ms_until_end_of_month()
            )
        except Exception as exc:  # noqa: BLE001 - usage write is best-effort
            self._logger.warning(f"Token usage write failed: {exc}")
        return True

    async def get_token_usage(self, user_id: str, period: Literal["daily", "monthly"]) -> int:
        """Return current token usage for the user within the period."""
        key = self._token_key(user_id, period)
        try:
            value = await self._backend.get(key)
        except Exception:  # noqa: BLE001 - unreadable usage reads as zero
            return 0
        return int(value) if value else 0

    # --- private helpers ---

    @staticmethod
    def _cache_key(user_id: str, message: str) -> str:
        digest = hashlib.sha256(message.lower().strip().encode("utf-8")).hexdigest()[:16]
        return f"ai-cache:{user_id}:{digest}"

    @staticmethod
    def _token_key(user_id: str, period: Literal["daily", "monthly"]) -> str:
        now = datetime.now(timezone.utc)
        if period == "daily":
            return f"ai-tokens:{user_id}:daily:{now.strftime('%Y-%m-%d')}"
        return f"ai-tokens:{user_id}:monthly:{now.strftime('%Y-%m')}"


def _ms_until_end_of_day() -> int:
    now = datetime.now(timezone.utc)
    end = now.replace(hour=23, minute=59, second=59, microsecond=999_000)
    return max(0, int((end - now).total_seconds() * 1000))


def _ms_until_end_of_month() -> int:
    now = datetime.now(timezone.utc)
    if now.month == 12:
        start_next = now.replace(
            year=now.year + 1, month=1, day=1, hour=0, minute=0, second=0, microsecond=0
        )
    else:
        start_next = now.replace(
            month=now.month + 1, day=1, hour=0, minute=0, second=0, microsecond=0
        )
    return max(0, int((start_next - now).total_seconds() * 1000))
