"""Tests for the agent abstraction."""

from __future__ import annotations

import threading

import pytest

from evalith import Agent, AgentRun, CallableAgent, Span, SpanKind
from evalith.core.exceptions import AgentExecutionError


async def test_async_callable_returning_run_is_passed_through() -> None:
    async def run(value: str) -> AgentRun:
        return AgentRun(output=value, spans=[Span(name="step", kind=SpanKind.OTHER)])

    agent = CallableAgent(run)
    result = await agent.run("hello")

    assert result.output == "hello"
    assert result.spans[0].name == "step"
    assert agent.name == "run"


async def test_plain_return_value_is_wrapped() -> None:
    def run(value: int) -> int:
        return value * 2

    agent = CallableAgent(run, name="doubler")

    assert agent.name == "doubler"
    assert (await agent.run(21)).output == 42


async def test_sync_callables_run_off_the_event_loop_thread() -> None:
    caller_thread = threading.get_ident()

    def run(value: str) -> str:
        return f"{value}:{threading.get_ident()}"

    agent = CallableAgent(run)
    output = (await agent.run("x")).output

    assert output.startswith("x:")
    assert int(output.split(":")[1]) != caller_thread


async def test_exceptions_are_wrapped_with_cause() -> None:
    def run(value: str) -> str:
        raise RuntimeError("tool exploded")

    agent = CallableAgent(run, name="broken")

    with pytest.raises(AgentExecutionError, match="agent 'broken' raised: tool exploded") as info:
        await agent.run("x")
    assert isinstance(info.value.__cause__, RuntimeError)


async def test_callable_agent_satisfies_protocol() -> None:
    agent = CallableAgent(lambda value: value, name="lambda")
    assert isinstance(agent, Agent)
