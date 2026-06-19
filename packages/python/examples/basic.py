"""Basic usage of ai-cost-controls (Python).

Run: python examples/basic.py
"""

from __future__ import annotations

import asyncio

from ai_cost_controls import CostControls


async def main() -> None:
    controls = CostControls(config={"rate_limit_per_minute": 20, "daily_token_budget": 100_000})

    user_id = "user-123"
    user_message = "Summarize today's clinic notes."

    # 1. Rate-limit the request before doing paid work.
    if not await controls.check_rate_limit(user_id):
        raise RuntimeError("Rate limited")

    # 2. Serve from cache when possible.
    cached = await controls.get_cached_response(user_id, user_message)
    if cached is not None:
        print(f"cache hit: {cached}")
        return

    # 3. (Call your model here.) Then cache + record token usage.
    ai_response = "…model output…"
    input_tokens, output_tokens = 800, 250

    if not await controls.track_token_usage(user_id, input_tokens, output_tokens):
        raise RuntimeError("Token budget exhausted")

    await controls.cache_response(user_id, user_message, ai_response)
    print(f"served + cached: {ai_response}")


if __name__ == "__main__":
    asyncio.run(main())
