"""Tests for tool-call evaluators."""

from __future__ import annotations

from typing import Any

import pytest

from evalith import EvaluationCase, Example, Span, ToolCall, Trace
from evalith.core.exceptions import EvaluatorError
from evalith.evaluators import (
    ToolArgumentsEvaluator,
    ToolSequenceEvaluator,
    ToolSuccessEvaluator,
)


def make_case(
    calls: list[ToolCall],
    *,
    metadata: dict[str, Any] | None = None,
) -> EvaluationCase:
    example = Example(id="case", input="q", metadata=metadata or {})
    trace = Trace(
        input="q",
        spans=[
            Span.tool(
                call.name,
                arguments=call.arguments,
                result=call.result,
                error=call.error,
            )
            for call in calls
        ],
    )
    return EvaluationCase(example=example, trace=trace)


async def test_sequence_passes_with_ordered_subsequence() -> None:
    evaluator = ToolSequenceEvaluator(["search", "fetch"])
    case = make_case(
        [
            ToolCall(name="search", arguments={"q": "x"}),
            ToolCall(name="other"),
            ToolCall(name="fetch"),
        ]
    )

    result = await evaluator.evaluate(case)

    assert result is not None
    assert result.passed is True
    assert result.score == 1.0
    extras = next(
        e for e in result.evidence if e.description == "Extra tool calls beyond expectation"
    )
    assert extras.data == ["other"]


async def test_sequence_fails_and_scores_partial_coverage() -> None:
    evaluator = ToolSequenceEvaluator(["search", "fetch"])
    result = await evaluator.evaluate(make_case([ToolCall(name="search")]))

    assert result is not None
    assert result.passed is False
    assert result.score == pytest.approx(0.5)
    assert result.failure is not None
    assert result.failure.reason == "tool_sequence_mismatch"
    assert result.failure.details["missing"] == ["fetch"]


async def test_sequence_ordered_mode_rejects_wrong_order() -> None:
    calls = [ToolCall(name="fetch"), ToolCall(name="search")]

    ordered = await ToolSequenceEvaluator(["search", "fetch"]).evaluate(make_case(calls))
    unordered = await ToolSequenceEvaluator(["search", "fetch"], ordered=False).evaluate(
        make_case(calls)
    )

    assert ordered is not None
    assert ordered.passed is False
    assert unordered is not None
    assert unordered.passed is True


async def test_sequence_reads_expectation_from_metadata() -> None:
    evaluator = ToolSequenceEvaluator()
    case = make_case([ToolCall(name="search")], metadata={"expected_tools": "search"})

    assert evaluator.applies_to(case) is True
    result = await evaluator.evaluate(case)
    assert result is not None
    assert result.passed is True


async def test_sequence_without_expectation_does_not_apply() -> None:
    evaluator = ToolSequenceEvaluator()
    assert evaluator.applies_to(make_case([ToolCall(name="search")])) is False


async def test_sequence_rejects_empty_expectation_and_bad_metadata() -> None:
    with pytest.raises(EvaluatorError, match="must not be empty"):
        ToolSequenceEvaluator([])

    evaluator = ToolSequenceEvaluator()
    with pytest.raises(EvaluatorError, match="must be a string or a list"):
        evaluator.applies_to(make_case([ToolCall(name="search")], metadata={"expected_tools": 42}))


async def test_arguments_passes_on_subset_match() -> None:
    evaluator = ToolArgumentsEvaluator({"search": {"query": "paris"}})
    case = make_case([ToolCall(name="search", arguments={"query": "paris", "limit": 5})])

    assert evaluator.applies_to(case) is True
    result = await evaluator.evaluate(case)

    assert result is not None
    assert result.passed is True
    assert result.score == 1.0


async def test_arguments_reports_mismatch_details() -> None:
    evaluator = ToolArgumentsEvaluator({"search": {"query": "paris"}})
    result = await evaluator.evaluate(
        make_case([ToolCall(name="search", arguments={"query": "rome"})])
    )

    assert result is not None
    assert result.passed is False
    assert result.failure is not None
    assert result.failure.reason == "tool_argument_mismatch"
    mismatch = result.failure.details["mismatches"][0]
    assert mismatch["tool"] == "search"
    assert mismatch["mismatches"]["query"] == {"expected": "paris", "actual": "rome"}


async def test_arguments_ignores_tools_that_were_not_called() -> None:
    evaluator = ToolArgumentsEvaluator({"search": {"query": "paris"}})
    assert evaluator.applies_to(make_case([ToolCall(name="other")])) is False


async def test_arguments_reads_metadata_expectation() -> None:
    evaluator = ToolArgumentsEvaluator()
    case = make_case(
        [ToolCall(name="search", arguments={"query": "paris"})],
        metadata={"expected_tool_arguments": {"search": {"query": "paris"}}},
    )

    assert evaluator.applies_to(case) is True
    result = await evaluator.evaluate(case)
    assert result is not None
    assert result.passed is True


async def test_arguments_rejects_malformed_metadata() -> None:
    evaluator = ToolArgumentsEvaluator()
    case = make_case(
        [ToolCall(name="search", arguments={"query": "paris"})],
        metadata={"expected_tool_arguments": "not-a-mapping"},
    )
    with pytest.raises(EvaluatorError, match="must be a mapping"):
        evaluator.applies_to(case)


async def test_arguments_rejects_non_mapping_tool_arguments() -> None:
    evaluator = ToolArgumentsEvaluator()
    case = make_case(
        [ToolCall(name="search", arguments={"query": "paris"})],
        metadata={"expected_tool_arguments": {"search": "not-a-mapping"}},
    )
    with pytest.raises(EvaluatorError, match=r"\['search'\]"):
        evaluator.applies_to(case)


async def test_tool_success_passes_when_all_calls_succeed() -> None:
    case = make_case([ToolCall(name="search"), ToolCall(name="fetch")])

    assert ToolSuccessEvaluator().applies_to(case) is True
    result = await ToolSuccessEvaluator().evaluate(case)

    assert result is not None
    assert result.passed is True
    assert result.score == 1.0


async def test_tool_success_scores_failed_fraction() -> None:
    case = make_case(
        [
            ToolCall(name="search"),
            ToolCall(name="fetch", error="timeout"),
        ]
    )
    result = await ToolSuccessEvaluator().evaluate(case)

    assert result is not None
    assert result.passed is False
    assert result.score == pytest.approx(0.5)
    assert result.failure is not None
    assert result.failure.reason == "tool_call_failed"
    assert result.failure.details["failed_tools"] == ["fetch"]


async def test_tool_success_does_not_apply_without_tools() -> None:
    assert ToolSuccessEvaluator().applies_to(make_case([])) is False
