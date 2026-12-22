"""Tests for trajectory evaluators."""

from __future__ import annotations

from typing import Any

import pytest

from evalith import EvaluationCase, Example, Span, SpanKind, Trace
from evalith.core.exceptions import ConfigurationError
from evalith.evaluators import LoopDetectionEvaluator, StepBudgetEvaluator


def make_case(
    *,
    spans: list[Span] | None = None,
    metadata: dict[str, Any] | None = None,
) -> EvaluationCase:
    example = Example(id="case", input="q", metadata=metadata or {})
    trace = Trace(input="q", spans=spans or [])
    return EvaluationCase(example=example, trace=trace)


def calls(*names: str) -> list[Span]:
    return [Span.tool(name, arguments={"q": "x"}) for name in names]


async def test_step_budget_passes_within_metadata_budget() -> None:
    evaluator = StepBudgetEvaluator()
    case = make_case(spans=calls("search", "fetch"), metadata={"max_steps": 3})

    assert evaluator.applies_to(case) is True
    result = await evaluator.evaluate(case)

    assert result is not None
    assert result.passed is True
    assert result.score == 1.0
    assert result.metadata == {"steps": 2, "budget": 3}


async def test_step_budget_scores_overruns_proportionally() -> None:
    evaluator = StepBudgetEvaluator(max_steps=2)
    span = Span(name="step", kind=SpanKind.OTHER)
    result = await evaluator.evaluate(make_case(spans=[span, span, span]))

    assert result is not None
    assert result.passed is False
    assert result.score == pytest.approx(2 / 3)
    assert result.failure is not None
    assert result.failure.reason == "step_budget_exceeded"
    assert result.failure.details["over_by"] == 1


async def test_step_budget_constructor_overrides_metadata() -> None:
    evaluator = StepBudgetEvaluator(max_steps=1)
    case = make_case(spans=calls("search", "fetch"), metadata={"max_steps": 10})
    result = await evaluator.evaluate(case)

    assert result is not None
    assert result.passed is False


async def test_step_budget_without_any_budget_does_not_apply() -> None:
    assert StepBudgetEvaluator().applies_to(make_case(spans=calls("search"))) is False


def test_step_budget_rejects_invalid_configuration() -> None:
    with pytest.raises(ConfigurationError, match="positive"):
        StepBudgetEvaluator(max_steps=0)
    with pytest.raises(ConfigurationError, match="positive"):
        StepBudgetEvaluator(max_steps=-2)
    with pytest.raises(ConfigurationError, match="positive"):
        StepBudgetEvaluator(max_steps=True)


async def test_step_budget_rejects_invalid_metadata() -> None:
    evaluator = StepBudgetEvaluator()
    case = make_case(spans=calls("search"), metadata={"max_steps": "many"})
    with pytest.raises(ConfigurationError, match="max_steps"):
        evaluator.applies_to(case)


async def test_loop_detection_passes_at_threshold() -> None:
    evaluator = LoopDetectionEvaluator()
    case = make_case(spans=calls("search", "search", "search"))

    assert evaluator.applies_to(case) is True
    result = await evaluator.evaluate(case)

    assert result is not None
    assert result.passed is True
    assert result.metadata["max_repeat_run"] == 3


async def test_loop_detection_flags_repeated_signature() -> None:
    evaluator = LoopDetectionEvaluator()
    result = await evaluator.evaluate(
        make_case(spans=calls("search", "search", "search", "search"))
    )

    assert result is not None
    assert result.passed is False
    assert result.score == 0.0
    assert result.failure is not None
    assert result.failure.reason == "repeated_tool_calls"
    assert result.failure.details["repeats"] == 4


async def test_loop_detection_ignores_different_arguments() -> None:
    spans = [
        Span.tool("search", arguments={"q": "a"}),
        Span.tool("search", arguments={"q": "b"}),
        Span.tool("search", arguments={"q": "c"}),
    ]
    result = await LoopDetectionEvaluator().evaluate(make_case(spans=spans))

    assert result is not None
    assert result.passed is True


async def test_loop_detection_ignores_alternating_calls() -> None:
    spans = calls("search", "fetch", "search", "fetch", "search")
    result = await LoopDetectionEvaluator(max_repeats=2).evaluate(make_case(spans=spans))

    assert result is not None
    assert result.passed is True


async def test_loop_detection_reads_metadata_threshold() -> None:
    evaluator = LoopDetectionEvaluator(max_repeats=5)
    case = make_case(
        spans=calls("search", "search", "search"),
        metadata={"max_tool_repeats": 2},
    )
    result = await evaluator.evaluate(case)

    assert result is not None
    assert result.passed is False


async def test_loop_detection_does_not_apply_without_tool_calls() -> None:
    assert LoopDetectionEvaluator().applies_to(make_case(spans=[])) is False


def test_loop_detection_validates_threshold() -> None:
    with pytest.raises(ConfigurationError, match="at least 2"):
        LoopDetectionEvaluator(max_repeats=1)
    with pytest.raises(ConfigurationError, match="positive"):
        LoopDetectionEvaluator(max_repeats=0)


async def test_loop_detection_rejects_invalid_metadata() -> None:
    evaluator = LoopDetectionEvaluator()
    case = make_case(
        spans=calls("search", "search"),
        metadata={"max_tool_repeats": 1},
    )
    with pytest.raises(ConfigurationError, match="at least 2"):
        await evaluator.evaluate(case)


def test_tool_call_signature_is_order_independent() -> None:
    first = Span.tool("search", arguments={"a": 1, "b": 2})
    second = Span.tool("search", arguments={"b": 2, "a": 1})
    trace = Trace(spans=[first, second])
    assert trace.tool_calls[0].arguments == trace.tool_calls[1].arguments
