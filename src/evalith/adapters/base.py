"""Adapter protocol and registry.

Adapters translate a framework-specific execution record into the common
:class:`~evalith.core.agent.AgentRun` representation. No concrete framework
adapter ships yet; this module defines the seam they will implement and a
registry so applications can register their own without patching Evalith.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from evalith.core.agent import AgentRun
from evalith.core.exceptions import AdapterError

__all__ = [
    "TraceAdapter",
    "available_adapters",
    "get_adapter",
    "register_adapter",
    "unregister_adapter",
]


@runtime_checkable
class TraceAdapter(Protocol):
    """Converts one framework payload into an :class:`AgentRun`."""

    name: str

    def to_agent_run(self, payload: Any) -> AgentRun:
        """Convert ``payload`` or raise :class:`AdapterError`."""
        ...


_REGISTRY: dict[str, TraceAdapter] = {}


def register_adapter(adapter: TraceAdapter, *, replace: bool = False) -> None:
    """Register an adapter instance under its ``name``.

    Raises :class:`AdapterError` on an empty name or a duplicate registration
    unless ``replace`` is true.
    """
    name = getattr(adapter, "name", "")
    if not isinstance(name, str) or not name:
        raise AdapterError("adapter must expose a non-empty string 'name'")
    if not callable(getattr(adapter, "to_agent_run", None)):
        raise AdapterError(f"adapter {name!r} must implement to_agent_run()")
    if name in _REGISTRY and not replace:
        raise AdapterError(f"adapter {name!r} is already registered; pass replace=True to override")
    _REGISTRY[name] = adapter


def unregister_adapter(name: str) -> None:
    """Remove a registered adapter, raising :class:`AdapterError` if absent."""
    try:
        del _REGISTRY[name]
    except KeyError as exc:
        raise AdapterError(f"no adapter registered under {name!r}") from exc


def get_adapter(name: str) -> TraceAdapter:
    """Return a registered adapter by name."""
    try:
        return _REGISTRY[name]
    except KeyError as exc:
        known = ", ".join(sorted(_REGISTRY)) or "none"
        raise AdapterError(f"unknown adapter {name!r}; registered adapters: {known}") from exc


def available_adapters() -> list[str]:
    """Names of registered adapters, sorted."""
    return sorted(_REGISTRY)
