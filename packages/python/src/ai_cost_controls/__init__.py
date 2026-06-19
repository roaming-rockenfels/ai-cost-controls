"""ai-cost-controls — framework-agnostic AI cost controls for Python.

Per-client rate limiting, token-budget tracking, and response caching with a
pluggable async cache backend and zero runtime dependencies. The Python
counterpart of the TypeScript package in the same repository.
"""

from __future__ import annotations

from .cost_controls import CostControls
from .in_memory_backend import InMemoryCacheBackend
from .interfaces import (
    DEFAULT_CONFIG,
    CacheBackend,
    ConfigLoader,
    ConfigOverrides,
    CostControlsConfig,
    Logger,
)

__all__ = [
    "DEFAULT_CONFIG",
    "CacheBackend",
    "ConfigLoader",
    "ConfigOverrides",
    "CostControls",
    "CostControlsConfig",
    "InMemoryCacheBackend",
    "Logger",
]

__version__ = "0.1.0"
