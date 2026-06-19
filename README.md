# ai-cost-controls

Framework-agnostic AI cost controls — **per-client rate limiting, token budget
tracking, and response caching** with pluggable backends and **zero runtime
dependencies**. The same model, implemented natively in **TypeScript** and
**Python**.

Put a cap on what an LLM endpoint can cost and how fast it can be hit, without
tying yourself to a framework or a specific cache/store.

## Packages

| Language | Package | Install | Docs |
|----------|---------|---------|------|
| TypeScript | [`packages/typescript`](packages/typescript) | `npm install ai-cost-controls` | [README](packages/typescript/README.md) |
| Python | [`packages/python`](packages/python) | `pip install ai-cost-controls` | [README](packages/python/README.md) |

Both expose the same surface — `checkRateLimit`/`check_rate_limit`,
`getCachedResponse`/`get_cached_response`, `cacheResponse`/`cache_response`,
`trackTokenUsage`/`track_token_usage`, `getTokenUsage`/`get_token_usage`,
`getConfig`/`get_config` — using each language's idioms (camelCase + Promises in
TS, snake_case + async in Python).

## The model (shared across languages)

- **Rate limit** — a per-client rolling 60-second window (`rateLimitPerMinute`).
  Always **in-process** (a local sliding window), never routed through the cache
  backend; it's a hot path and per-instance limiting is the intended behavior.
- **Token budget** — rolling **daily** and **monthly** ceilings. Counters live in
  the pluggable backend, so budgets hold across processes when a shared backend
  (e.g. Redis) is supplied.
- **Response cache** — identical (normalized, case-insensitive, trimmed) queries
  are served from the backend with a configurable TTL.
- **Pluggable backend** — implement a tiny `get`/`set(ttl)` interface against
  Redis, an async KV client, Cloudflare KV, etc., or use the built-in in-memory
  backend for single-process use.

Default ceilings are identical in both languages: 20 req/min, 300s cache TTL,
100k tokens/day, 2M tokens/month.

## Repository layout

```
packages/
  typescript/   # npm package (tsc build, jest)
  python/       # PyPI package (hatchling, pytest)
```

**Adding another language:** add `packages/<language>/` implementing the same
six operations and the `get`/`set(ttl)` backend interface, mirroring the parity
tests in the existing packages. Nothing else in the repo needs to change.

## Development

```bash
# TypeScript
cd packages/typescript && npm install && npm test && npm run build

# Python
cd packages/python && pip install -e ".[dev]" && pytest && ruff check . && mypy src
```

## License

MIT — see [LICENSE](LICENSE).
