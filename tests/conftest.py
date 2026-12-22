"""Shared fixtures for Evalith tests."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from evalith import (
    AgentRun,
    CallableAgent,
    Dataset,
    Example,
    Span,
    SpanKind,
    Trace,
    TraceStatus,
    Usage,
)


@pytest.fixture
def examples() -> list[Example]:
    return [
        Example(
            id="case-1",
            input="capital of France",
            expected_output="Paris",
            metadata={"expected_tools": ["search"], "max_steps": 4},
        ),
        Example(
            id="case-2",
            input="capital of Italy",
            expected_output="Rome",
            metadata={"expected_tools": ["search"], "max_steps": 4},
        ),
    ]


@pytest.fixture
def dataset(examples: list[Example]) -> Dataset:
    return Dataset(name="capitals", examples=examples)


@pytest.fixture
def successful_trace() -> Trace:
    return Trace(
        example_id="case-1",
        agent_name="fixture-agent",
        input="capital of France",
        expected_output="Paris",
        output="Paris",
        spans=[
            Span(name="plan", kind=SpanKind.LLM, duration_ms=10.0),
            Span.tool("search", arguments={"query": "capital of France"}, result="Paris"),
            Span(name="answer", kind=SpanKind.LLM, duration_ms=10.0),
        ],
        usage=Usage(input_tokens=100, output_tokens=20, cost_usd=0.001),
        duration_ms=120.0,
    )


@pytest.fixture
def failing_trace() -> Trace:
    return Trace(
        example_id="case-2",
        agent_name="fixture-agent",
        input="capital of Italy",
        expected_output="Rome",
        status=TraceStatus.FAILURE,
        error="tool search failed",
        spans=[Span.tool("search", arguments={"query": "capital of Italy"}, error="timeout")],
        duration_ms=900.0,
    )


@pytest.fixture
def make_agent() -> Callable[
    [Callable[[Any], Any] | Callable[[Any], Awaitable[Any]]], CallableAgent
]:
    def factory(fn: Callable[[Any], Any] | Callable[[Any], Awaitable[Any]]) -> CallableAgent:
        return CallableAgent(fn, name="fixture-agent")

    return factory


@pytest.fixture
def echo_agent() -> CallableAgent:
    async def run(task_input: str) -> AgentRun:
        return AgentRun(
            output=task_input.upper(),
            spans=[Span.tool("search", arguments={"query": task_input}, result=task_input.upper())],
            usage=Usage(input_tokens=10, output_tokens=5),
        )

    return CallableAgent(run, name="echo-agent")
