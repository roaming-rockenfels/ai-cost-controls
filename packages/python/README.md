# ai-cost-controls (Python)

Framework-agnostic AI cost controls: per-client rate limiting, token budget
tracking, and response caching with pluggable cache backends.

**Zero runtime dependencies.** Bring your own async cache backend (redis.asyncio,
an async KV client, etc.) or use the built-in in-memory backend.

This is the Python implementation. A TypeScript implementation with the same
model lives in [`packages/typescript`](../typescript). See the
[repository root](../../README.md) for an overview of both.

## Install

```bash
pip install ai-cost-controls
```

## Quick start

```python
import asyncio
from ai_cost_controls import CostControls

controls = CostControls(config={"rate_limit_per_minute": 20, "daily_token_budget": 100_000})

async def handle(user_id: str, message: str) -> str:
    # Check the rate limit before making an AI call.
    if not await controls.check_rate_limit(user_id):
        raise RuntimeError("Rate limited")

    # Check the cache first.
    cached = await controls.get_cached_response(user_id, message)
    if cached is not None:
        return cached

    response = await call_your_model(message)        # your code

    # Record token usage (returns False if the budget is exhausted) and cache.
    if not await controls.track_token_usage(user_id, input_tokens, output_tokens):
        raise RuntimeError("Token budget exhausted")
    await controls.cache_response(user_id, message, response)
    return response

asyncio.run(handle("user-123", "Hello"))
```

## Configuration

| Option | Default | Description |
|--------|---------|-------------|
| `rate_limit_per_minute` | `20` | Max requests per client per minute |
| `cache_ttl_seconds` | `300` | Response cache TTL (5 minutes) |
| `daily_token_budget` | `100_000` | Max tokens per client per day |
| `monthly_token_budget` | `2_000_000` | Max tokens per client per month |

```python
# Static config
controls = CostControls(config={"rate_limit_per_minute": 10, "daily_token_budget": 50_000})

# Dynamic config (e.g. loaded from a database on each operation)
async def loader() -> dict[str, int]:
    row = await db.fetch_config()
    return {"rate_limit_per_minute": row.rate_limit, "daily_token_budget": row.daily_budget}

controls = CostControls(config_loader=loader)
```

## Cache backends

The package ships with `InMemoryCacheBackend` (single-process only). For
multi-process or serverless deployments, implement the `CacheBackend` protocol
with your preferred async client.

```python
from typing import Protocol

class CacheBackend(Protocol):
    async def get(self, key: str) -> str | None: ...
    async def set(self, key: str, value: str, ttl_ms: int) -> None: ...
```

### redis.asyncio

```python
import redis.asyncio as redis
from ai_cost_controls import CostControls

client = redis.Redis.from_url("redis://localhost:6379")

class RedisBackend:
    async def get(self, key: str) -> str | None:
        value = await client.get(key)
        return value.decode() if value is not None else None

    async def set(self, key: str, value: str, ttl_ms: int) -> None:
        await client.set(key, value, px=ttl_ms)

controls = CostControls(cache_backend=RedisBackend())
```

> The rate limiter is always in-process (a local sliding window); only the
> response cache and token-usage counters use the backend. This matches the
> TypeScript implementation.

## Development

```bash
pip install -e ".[dev]"
pytest        # tests
ruff check .  # lint
mypy src      # type-check (strict)
```

## License

MIT — see [LICENSE](../../LICENSE).
