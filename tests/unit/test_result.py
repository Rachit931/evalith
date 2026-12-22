"""Tests for result models and aggregation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from evalith import (
    EvaluationCategory,
    EvaluationReport,
    EvaluationResult,
    Evidence,
    ExampleResult,
    FailureInfo,
    Trace,
)
from evalith.core.result import summarize_results


def make_result(
    *,
    metric: str = "exact_match",
    category: EvaluationCategory = EvaluationCategory.OUTCOME,
    score: float | None = 1.0,
    passed: bool | None = True,
    failure: FailureInfo | None = None,
) -> EvaluationResult:
    return EvaluationResult(
        evaluator=f"test.{metric}",
        metric=metric,
        category=category,
        score=score,
        passed=passed,
        failure=failure,
        evidence=[Evidence(kind="output", data="x")],
    )


def test_passing_result_cannot_carry_failure() -> None:
    with pytest.raises(ValidationError, match="passing result cannot carry failure"):
        make_result(passed=True, failure=FailureInfo(reason="bad", message="bad"))


def test_example_result_aggregation_is_conservative() -> None:
    trace = Trace()
    assert ExampleResult(example_id="a", trace=trace).passed is None

    ungated = ExampleResult(
        example_id="a",
        trace=trace,
        results=[make_result(score=None, passed=None)],
    )
    assert ungated.passed is None

    mixed = ExampleResult(
        example_id="a",
        trace=trace,
        results=[make_result(), make_result(metric="tool_success", passed=None)],
    )
    assert mixed.passed is True

    failed = ExampleResult(
        example_id="a",
        trace=trace,
        results=[make_result(), make_result(metric="tool_success", passed=False)],
    )
    assert failed.passed is False
    assert [result.metric for result in failed.failed_results] == ["tool_success"]


def test_metric_lookup_returns_first_match() -> None:
    example = ExampleResult(
        example_id="a",
        trace=Trace(),
        results=[make_result(), make_result(metric="other", passed=None)],
    )
    result = example.metric("other")
    assert result is not None
    assert result.metric == "other"
    assert example.metric("missing") is None


def test_summarize_results_computes_means_and_pass_rates() -> None:
    results = [
        make_result(score=1.0, passed=True),
        make_result(score=0.0, passed=False, failure=FailureInfo(reason="m", message="m")),
        make_result(
            metric="latency_ms", category=EvaluationCategory.PERFORMANCE, score=None, passed=None
        ),
        make_result(
            metric="no_tool_loops", category=EvaluationCategory.TRAJECTORY, score=1.0, passed=True
        ),
    ]

    summary = {item.metric: item for item in summarize_results(results)}

    assert summary["exact_match"].evaluations == 2
    assert summary["exact_match"].scored == 2
    assert summary["exact_match"].mean_score == pytest.approx(0.5)
    assert summary["exact_match"].pass_rate == pytest.approx(0.5)
    assert summary["latency_ms"].mean_score is None
    assert summary["latency_ms"].pass_rate is None
    assert summary["no_tool_loops"].category is EvaluationCategory.TRAJECTORY


def test_report_aggregates_examples_and_failures() -> None:
    good = ExampleResult(example_id="a", trace=Trace(), results=[make_result()])
    bad = ExampleResult(
        example_id="b",
        trace=Trace(),
        results=[
            make_result(
                passed=False,
                score=0.0,
                failure=FailureInfo(reason="output_mismatch", message="wrong"),
            )
        ],
    )
    report = EvaluationReport(suite="suite", examples=[good, bad])

    assert report.total_examples == 2
    assert report.passed_examples == 1
    assert report.failed_examples == 1
    assert report.pass_rate == pytest.approx(0.5)
    assert [metric.metric for metric in report.metrics] == ["exact_match"]
    assert report.example("a") is good
    assert report.example("missing") is None
    assert report.failures()[0][0] == "b"
    assert report.failures()[0][1].failure is not None


def test_report_pass_rate_is_none_without_gated_examples() -> None:
    report = EvaluationReport(suite="empty")
    assert report.pass_rate is None
    assert report.total_examples == 0
    assert report.failures() == []
