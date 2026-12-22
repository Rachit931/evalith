"""Structured evaluation results and reports.

Every evaluator returns an :class:`EvaluationResult` carrying a score, an
optional pass/fail decision, a human-readable explanation, and evidence. Nothing
is scored without a reason attached, which keeps results auditable and
comparable across agent versions.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from evalith.core.trace import Trace

__all__ = [
    "EvaluationCategory",
    "EvaluationReport",
    "EvaluationResult",
    "Evidence",
    "ExampleResult",
    "FailureInfo",
    "MetricSummary",
    "summarize_results",
]


class EvaluationCategory(StrEnum):
    """The evaluation dimension a metric belongs to."""

    OUTCOME = "outcome"
    TRAJECTORY = "trajectory"
    TOOL_CALLS = "tool_calls"
    RELIABILITY = "reliability"
    PERFORMANCE = "performance"


class Evidence(BaseModel):
    """A piece of data supporting a score."""

    model_config = ConfigDict(extra="forbid")

    kind: str = Field(
        min_length=1,
        description="Evidence type, e.g. 'output', 'expected_output', 'tool_call', 'metric'.",
    )
    description: str | None = None
    data: Any = None


class FailureInfo(BaseModel):
    """Machine-readable diagnosis attached to a failed result."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, description="Stable code, e.g. 'output_mismatch'.")
    message: str = Field(min_length=1, description="Human-readable description.")
    details: dict[str, Any] = Field(default_factory=dict)


class EvaluationResult(BaseModel):
    """Outcome of applying one evaluator to one execution."""

    model_config = ConfigDict(extra="forbid")

    evaluator: str = Field(min_length=1)
    metric: str = Field(min_length=1)
    category: EvaluationCategory

    score: float | None = Field(
        default=None,
        description="Numeric score. Deterministic pass/fail metrics use 0.0 or 1.0; "
        "graded metrics use a documented range.",
    )
    passed: bool | None = Field(
        default=None,
        description="Pass/fail decision when the metric has a threshold. None means "
        "the metric is reported but not gated, or was not evaluated.",
    )

    explanation: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    failure: FailureInfo | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_failure(self) -> Self:
        if self.failure is not None and self.passed is True:
            raise ValueError("a passing result cannot carry failure information")
        return self

    @property
    def ok(self) -> bool:
        """True only when the result explicitly passed."""
        return self.passed is True


class ExampleResult(BaseModel):
    """All evaluator results for one dataset example."""

    model_config = ConfigDict(extra="forbid")

    example_id: str
    trace: Trace
    results: list[EvaluationResult] = Field(default_factory=list)

    @property
    def passed(self) -> bool | None:
        """Aggregate decision across gated metrics.

        ``False`` if any metric failed, ``True`` if every gated metric passed,
        and ``None`` when no metric gated the example (no results, or only
        ungated measurements). Evaluator crashes (``passed=None``) therefore do
        not count as agent failures.
        """
        gated = [result.passed for result in self.results if result.passed is not None]
        if not gated:
            return None
        return all(gated)

    @property
    def failed_results(self) -> list[EvaluationResult]:
        """Results that explicitly failed."""
        return [result for result in self.results if result.passed is False]

    def metric(self, name: str) -> EvaluationResult | None:
        """Return the first result for a metric name."""
        return next((result for result in self.results if result.metric == name), None)


class MetricSummary(BaseModel):
    """Aggregate statistics for one metric across examples."""

    model_config = ConfigDict(extra="forbid")

    metric: str
    category: EvaluationCategory
    evaluations: int = Field(ge=0)
    scored: int = Field(ge=0, description="Results carrying a numeric score.")
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    mean_score: float | None = None
    pass_rate: float | None = Field(
        default=None, description="passed / (passed + failed); None when nothing was gated."
    )


def summarize_results(results: Iterable[EvaluationResult]) -> list[MetricSummary]:
    """Aggregate results by metric, preserving first-appearance order."""
    grouped: dict[str, list[EvaluationResult]] = {}
    for result in results:
        grouped.setdefault(result.metric, []).append(result)

    summaries: list[MetricSummary] = []
    for metric, group in grouped.items():
        scores = [result.score for result in group if result.score is not None]
        passed = sum(1 for result in group if result.passed is True)
        failed = sum(1 for result in group if result.passed is False)
        decided = passed + failed
        summaries.append(
            MetricSummary(
                metric=metric,
                category=group[0].category,
                evaluations=len(group),
                scored=len(scores),
                passed=passed,
                failed=failed,
                mean_score=(sum(scores) / len(scores)) if scores else None,
                pass_rate=(passed / decided) if decided else None,
            )
        )
    return summaries


class EvaluationReport(BaseModel):
    """The result of evaluating a dataset with a suite of evaluators."""

    model_config = ConfigDict(extra="forbid")

    suite: str = Field(min_length=1)
    examples: list[ExampleResult] = Field(default_factory=list)
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_ms: float | None = Field(default=None, ge=0)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def metrics(self) -> list[MetricSummary]:
        """Metric summaries across every example in the report."""
        return summarize_results(result for example in self.examples for result in example.results)

    @property
    def total_examples(self) -> int:
        return len(self.examples)

    @property
    def passed_examples(self) -> int:
        return sum(1 for example in self.examples if example.passed is True)

    @property
    def failed_examples(self) -> int:
        return sum(1 for example in self.examples if example.passed is False)

    @property
    def pass_rate(self) -> float | None:
        """Fraction of gated examples that passed."""
        decided = self.passed_examples + self.failed_examples
        return (self.passed_examples / decided) if decided else None

    def example(self, example_id: str) -> ExampleResult | None:
        """Return the result for ``example_id``, or ``None``."""
        return next(
            (example for example in self.examples if example.example_id == example_id), None
        )

    def failures(self) -> list[tuple[str, EvaluationResult]]:
        """Every failing (example_id, result) pair, in report order."""
        return [
            (example.example_id, result)
            for example in self.examples
            for result in example.failed_results
        ]
