"""Framework-independent agent abstraction.

Evalith does not require agents to implement a specific base class. Anything
that exposes a ``name`` and an async ``run`` method returning an
:class:`AgentRun` satisfies the :class:`Agent` protocol. Adapters for concrete
frameworks live in :mod:`evalith.adapters` and translate framework-specific
executions into the same payload.
"""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from evalith.core.exceptions import AgentExecutionError
from evalith.core.trace import Span, Usage

__all__ = ["Agent", "AgentRun", "CallableAgent"]


class AgentRun(BaseModel):
    """What an agent returns to the evaluation engine.

    ``output`` is the user-visible result. ``spans``, ``usage``, and ``metadata``
    are the observable execution detail used by trajectory, tool-call, and
    performance evaluators.
    """

    model_config = ConfigDict(extra="forbid")

    output: Any = Field(default=None, description="Final agent output.")
    spans: list[Span] = Field(default_factory=list, description="Spans in execution order.")
    usage: Usage = Field(default_factory=Usage)
    metadata: dict[str, Any] = Field(default_factory=dict)


@runtime_checkable
class Agent(Protocol):
    """Structural interface for an evaluated agent."""

    name: str

    async def run(self, task_input: Any) -> AgentRun:
        """Execute the agent on ``task_input`` and return its output and trace data."""
        ...


class CallableAgent:
    """Adapt a plain function into an :class:`Agent`.

    The callable may return an :class:`AgentRun` (to supply spans and usage) or
    any other value, which is wrapped as the run output. Synchronous callables
    run in a worker thread so they do not block the event loop.
    """

    def __init__(
        self,
        fn: Callable[[Any], AgentRun | Any] | Callable[[Any], Awaitable[AgentRun | Any]],
        *,
        name: str | None = None,
    ) -> None:
        self._fn: Callable[[Any], Any] = fn
        self._is_async = inspect.iscoroutinefunction(fn)
        self.name = name or getattr(fn, "__name__", "callable_agent")

    async def run(self, task_input: Any) -> AgentRun:
        """Invoke the wrapped callable, normalising the result to an AgentRun."""
        try:
            if self._is_async:
                raw: Any = await self._fn(task_input)
            else:
                raw = await asyncio.to_thread(self._fn, task_input)
        except Exception as exc:
            raise AgentExecutionError(f"agent {self.name!r} raised: {exc}") from exc

        if isinstance(raw, AgentRun):
            return raw
        return AgentRun(output=raw)
