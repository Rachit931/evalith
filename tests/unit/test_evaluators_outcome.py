"""Tests for outcome evaluators."""

from __future__ import annotations

from typing import Any

import pytest

from evalith import EvaluationCase, Example, Trace, TraceStatus
from evalith.evaluators import ExactMatchEvaluator
from evalith.evaluators.outcome import ContainsExpectedEvaluator


def make_case(
    *,
    output: Any,
    expected: Any,
    metadata: dict[str, Any] | None = None,
    failed: bool = False,
) -> EvaluationCase:
    example = Example(
        id="case", input="question", expected_output=expected, metadata=metadata or {}
    )
    trace = Trace(
        input="question",
        expected_output=expected,
        output=output,
        status=TraceStatus.FAILURE if failed else TraceStatus.SUCCESS,
        error="agent failed" if failed else None,
        metadata={},
    )
    return EvaluationCase(example=example, trace=trace)


async def test_exact_match_passes_after_normalisation() -> None:
    evaluator = ExactMatchEvaluator()
    case = make_case(output="  PARIS  ", expected="paris")

    assert evaluator.applies_to(case)
    result = await evaluator.evaluate(case)

    assert result is not None
    assert result.passed is True
    assert result.score == 1.0
    assert result.failure is None
    assert result.evaluator == "outcome.exact_match"
    assert result.category.value == "outcome"


async def test_exact_match_is_brittle_on_punctuation() -> None:
    result = await ExactMatchEvaluator().evaluate(
        make_case(output="Paris, France", expected="Paris")
    )

    assert result is not None
    assert result.passed is False


async def test_exact_match_can_be_case_sensitive() -> None:
    evaluator = ExactMatchEvaluator(case_sensitive=True)
    result = await evaluator.evaluate(make_case(output="Paris", expected="paris"))

    assert result is not None
    assert result.passed is False
    assert result.failure is not None
    assert result.failure.details["case_sensitive"] is True


async def test_exact_match_mismatch_reports_reason_and_evidence() -> None:
    result = await ExactMatchEvaluator().evaluate(make_case(output="Rome", expected="Paris"))

    assert result is not None
    assert result.score == 0.0
    assert result.failure is not None
    assert result.failure.reason == "output_mismatch"
    assert result.failure.details["expected"] == "Paris"
    assert result.failure.details["actual"] == "Rome"
    assert {evidence.kind for evidence in result.evidence} == {"output", "expected_output"}


async def test_exact_match_requires_reference_and_output() -> None:
    evaluator = ExactMatchEvaluator()

    assert evaluator.applies_to(make_case(output=None, expected="Paris")) is False
    assert evaluator.applies_to(make_case(output="Paris", expected=None)) is False


async def test_exact_match_canonicalises_structured_values() -> None:
    result = await ExactMatchEvaluator().evaluate(
        make_case(output={"b": 1, "a": [1, 2]}, expected={"a": [1, 2], "b": 1})
    )

    assert result is not None
    assert result.passed is True


async def test_contains_passes_on_substring() -> None:
    result = await ContainsExpectedEvaluator().evaluate(
        make_case(output="The capital is Paris.", expected="paris")
    )

    assert result is not None
    assert result.passed is True
    assert result.score == 1.0


async def test_contains_reports_missing_content() -> None:
    result = await ContainsExpectedEvaluator().evaluate(
        make_case(output="The capital is Rome.", expected="Paris")
    )

    assert result is not None
    assert result.passed is False
    assert result.failure is not None
    assert result.failure.reason == "content_missing"


async def test_contains_rejects_empty_expectation() -> None:
    result = await ContainsExpectedEvaluator().evaluate(make_case(output="anything", expected=""))

    assert result is not None
    assert result.passed is False
    assert result.failure is not None
    assert result.failure.reason == "empty_expectation"


async def test_contains_is_case_sensitive_when_configured() -> None:
    evaluator = ContainsExpectedEvaluator(case_sensitive=True)
    result = await evaluator.evaluate(make_case(output="Paris", expected="paris"))

    assert result is not None
    assert result.passed is False


@pytest.mark.parametrize("output", [0, False, ""])
async def test_outcome_metrics_treat_falsy_but_present_outputs_as_judgeable(
    output: Any,
) -> None:
    """Only ``None`` means "not produced"; an empty string is a real output."""
    evaluator = ExactMatchEvaluator()
    case = make_case(output=output, expected="" if output == "" else output)

    assert evaluator.applies_to(case) is True
