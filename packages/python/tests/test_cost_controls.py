"""Parity tests for CostControls — mirrors packages/typescript/tests/cost-controls.spec.ts."""

from __future__ import annotations

from unittest.mock import AsyncMock

from ai_cost_controls import CostControls
from ai_cost_controls.interfaces import CacheBackend


class _SpyLogger:
    def __init__(self) -> None:
        self.warnings: list[str] = []

    def debug(self, msg: str) -> None:
        del msg

    def warning(self, msg: str) -> None:
        self.warnings.append(msg)


class TestGetConfig:
    async def test_returns_defaults(self) -> None:
        config = await CostControls().get_config()
        assert config.rate_limit_per_minute == 20
        assert config.cache_ttl_seconds == 300
        assert config.daily_token_budget == 100_000
        assert config.monthly_token_budget == 2_000_000

    async def test_merges_static_overrides(self) -> None:
        config = await CostControls(
            config={"rate_limit_per_minute": 10, "cache_ttl_seconds": 60}
        ).get_config()
        assert config.rate_limit_per_minute == 10
        assert config.cache_ttl_seconds == 60
        assert config.daily_token_budget == 100_000  # untouched default

    async def test_uses_config_loader_values(self) -> None:
        async def loader() -> dict[str, int]:
            return {"daily_token_budget": 50_000, "monthly_token_budget": 500_000}

        config = await CostControls(config_loader=loader).get_config()
        assert config.daily_token_budget == 50_000
        assert config.monthly_token_budget == 500_000

    async def test_config_loader_overrides_static(self) -> None:
        async def loader() -> dict[str, int]:
            return {"rate_limit_per_minute": 5}

        config = await CostControls(
            config={"rate_limit_per_minute": 10}, config_loader=loader
        ).get_config()
        assert config.rate_limit_per_minute == 5


class TestCheckRateLimit:
    async def test_allows_within_limit(self) -> None:
        assert await CostControls().check_rate_limit("user-1") is True

    async def test_blocks_when_exceeded(self) -> None:
        controls = CostControls(config={"rate_limit_per_minute": 3})
        assert await controls.check_rate_limit("user-1") is True
        assert await controls.check_rate_limit("user-1") is True
        assert await controls.check_rate_limit("user-1") is True
        assert await controls.check_rate_limit("user-1") is False

    async def test_tracks_per_user(self) -> None:
        controls = CostControls(config={"rate_limit_per_minute": 1})
        assert await controls.check_rate_limit("user-1") is True
        assert await controls.check_rate_limit("user-1") is False
        assert await controls.check_rate_limit("user-2") is True


class TestResponseCache:
    async def test_returns_none_for_uncached(self) -> None:
        assert await CostControls().get_cached_response("user-1", "test query") is None

    async def test_returns_cached_for_identical_query(self) -> None:
        controls = CostControls()
        await controls.cache_response("user-1", "test query", "cached answer")
        assert await controls.get_cached_response("user-1", "test query") == "cached answer"

    async def test_not_shared_across_users(self) -> None:
        controls = CostControls()
        await controls.cache_response("user-1", "test query", "cached answer")
        assert await controls.get_cached_response("user-2", "test query") is None

    async def test_case_insensitive_and_trim_aware(self) -> None:
        controls = CostControls()
        await controls.cache_response("user-1", "Test Query", "cached answer")
        assert await controls.get_cached_response("user-1", "  test query  ") == "cached answer"


class TestTrackTokenUsage:
    async def test_allows_within_budget(self) -> None:
        assert await CostControls().track_token_usage("user-1", 500, 200) is True

    async def test_rejects_when_daily_exceeded(self) -> None:
        controls = CostControls(config={"daily_token_budget": 1000})
        assert await controls.track_token_usage("user-1", 500, 300) is True  # 800
        assert await controls.track_token_usage("user-1", 200, 100) is False  # would hit 1100

    async def test_tracks_per_user(self) -> None:
        controls = CostControls(config={"daily_token_budget": 1000})
        assert await controls.track_token_usage("user-1", 900, 0) is True
        assert await controls.track_token_usage("user-2", 900, 0) is True


class TestGetTokenUsage:
    async def test_zero_when_none(self) -> None:
        assert await CostControls().get_token_usage("user-1", "daily") == 0

    async def test_accumulated_after_tracking(self) -> None:
        controls = CostControls()
        await controls.track_token_usage("user-1", 500, 200)
        assert await controls.get_token_usage("user-1", "daily") == 700


class TestCustomBackend:
    async def test_uses_provided_backend(self) -> None:
        backend = AsyncMock(spec=CacheBackend)
        backend.get.return_value = "from-backend"
        controls = CostControls(cache_backend=backend)
        assert await controls.get_cached_response("user-1", "query") == "from-backend"
        backend.get.assert_awaited()

    async def test_graceful_on_read_error(self) -> None:
        backend = AsyncMock(spec=CacheBackend)
        backend.get.side_effect = RuntimeError("connection refused")
        logger = _SpyLogger()
        controls = CostControls(cache_backend=backend, logger=logger)
        assert await controls.get_cached_response("user-1", "query") is None
        assert any("connection refused" in w for w in logger.warnings)

    async def test_graceful_on_write_error(self) -> None:
        backend = AsyncMock(spec=CacheBackend)
        backend.get.return_value = None
        backend.set.side_effect = RuntimeError("write failed")
        logger = _SpyLogger()
        controls = CostControls(cache_backend=backend, logger=logger)
        await controls.cache_response("user-1", "query", "response")  # must not raise
        assert any("write failed" in w for w in logger.warnings)
