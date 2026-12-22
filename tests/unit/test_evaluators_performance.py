"""Tests for performance evaluators."""

from __future__ import annotations

from typing import Any

import pytest

from evalith import EvaluationCase, Example, Trace, Usage
from evalith.core.exceptions import ConfigurationError
from evalith.evaluators import (
    CostBudgetEvaluator,
    LatencyBudgetEvaluator,
    TokenBudgetEvaluator,
)


def make_case(
    *,
    metadata: dict[str, Any] | None = None,
    usage: Usage | None = None,
    duration_ms: float | None = None,
) -> EvaluationCase:
    example = Example(id="case", input="q", metadata=metadata or {})
    trace = Trace(
        input="q",
        usage=usage or Usage(),
        duration_ms=duration_ms,
    )
    return EvaluationCase(example=example, trace=trace)


async def test_latency_passes_within_budget() -> None:
    evaluator = LatencyBudgetEvaluator()
    case = make_case(duration_ms=80.0, metadata={"max_duration_ms": 100})

    assert evaluator.applies_to(case) is True
    result = await evaluator.evaluate(case)

    assert result is not None
    assert result.passed is True
    assert result.score == 1.0
    assert result.metric == "latency_ms"


async def test_latency_grades_overruns() -> None:
    evaluator = LatencyBudgetEvaluator(budget_ms=100.0)
    result = await evaluator.evaluate(make_case(duration_ms=400.0))

    assert result is not None
    assert result.passed is False
    assert result.score == pytest.approx(0.25)
    assert result.failure is not None
    assert result.failure.reason == "latency_budget_exceeded"


async def test_latency_requires_budget_and_measurement() -> None:
    evaluator = LatencyBudgetEvaluator()
    assert evaluator.applies_to(make_case(duration_ms=10.0)) is False
    assert evaluator.applies_to(make_case(metadata={"max_duration_ms": 100})) is False
    assert evaluator.applies_to(make_case(metadata={"max_duration_ms": 100}, duration_ms=1)) is True


def test_latency_rejects_invalid_budget() -> None:
    with pytest.raises(ConfigurationError, match="budget_ms"):
        LatencyBudgetEvaluator(budget_ms=0)


async def test_token_budget_sums_reported_sides() -> None:
    evaluator = TokenBudgetEvaluator(budget_tokens=100)
    case = make_case(usage=Usage(input_tokens=60, output_tokens=30))

    result = await evaluator.evaluate(case)

    assert result is not None
    assert result.passed is True
    assert result.metadata["observed"] == 90.0


async def test_token_budget_uses_metadata_and_fails_overruns() -> None:
    evaluator = TokenBudgetEvaluator()
    case = make_case(usage=Usage(input_tokens=200), metadata={"max_total_tokens": 100})
    result = await evaluator.evaluate(case)

    assert result is not None
    assert result.passed is False
    assert result.score == pytest.approx(0.5)
    assert result.failure is not None
    assert result.failure.reason == "token_budget_exceeded"


async def test_token_budget_requires_usage() -> None:
    evaluator = TokenBudgetEvaluator(budget_tokens=100)
    assert evaluator.applies_to(make_case()) is False


def test_token_budget_rejects_invalid_budget() -> None:
    with pytest.raises(ConfigurationError):
        TokenBudgetEvaluator(budget_tokens=-1)


async def test_cost_budget_uses_utc_reporting() -> None:
    evaluator = CostBudgetEvaluator()
    case = make_case(usage=Usage(cost_usd=0.004), metadata={"max_cost_usd": 0.01})

    result = await evaluator.evaluate(case)

    assert result is not None
    assert result.passed is True
    assert result.metric == "cost_usd"


async def test_cost_budget_fails_overruns() -> None:
    evaluator = CostBudgetEvaluator(budget_usd=0.01)
    result = await evaluator.evaluate(make_case(usage=Usage(cost_usd=0.02)))

    assert result is not None
    assert result.passed is False
    assert result.failure is not None
    assert result.failure.reason == "cost_budget_exceeded"


async def test_cost_budget_requires_reported_cost() -> None:
    assert CostBudgetEvaluator(budget_usd=1.0).applies_to(make_case()) is False


def test_cost_budget_rejects_invalid_budget() -> None:
    with pytest.raises(ConfigurationError):
        CostBudgetEvaluator(budget_usd=-0.5)


async def test_performance_metadata_rejects_invalid_budget() -> None:
    evaluator = LatencyBudgetEvaluator()
    case = make_case(duration_ms=1.0, metadata={"max_duration_ms": -5})
    with pytest.raises(ConfigurationError, match="max_duration_ms"):
        evaluator.applies_to(case)
