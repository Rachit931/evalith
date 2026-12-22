"""Adapters that normalise framework-specific executions into Evalith traces."""

from __future__ import annotations

from evalith.adapters.base import (
    TraceAdapter,
    available_adapters,
    get_adapter,
    register_adapter,
    unregister_adapter,
)

__all__ = [
    "TraceAdapter",
    "available_adapters",
    "get_adapter",
    "register_adapter",
    "unregister_adapter",
]
