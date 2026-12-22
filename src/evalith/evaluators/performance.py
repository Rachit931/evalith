"""Performance evaluators: what did the run cost in time, tokens, and money?

Budgets are explicit. An evaluator with no budget configured does not apply, and
a trace that does not report usage is not scored. This prevents missing data
from being reported as good performance.
"""

from __future__ import annotations

from evalith.core.exceptions import ConfigurationError
from evalith.core.result import EvaluationCategory, EvaluationResult, Evidence, FailureInfo
from evalith.evaluators.base import EvaluationCase, Evaluator

__all__ = ["CostBudgetEvaluator", "LatencyBudgetEvaluator", "TokenBudgetEvaluator"]


def _budget(case: EvaluationCase, metadata_key: str, configured: float | None) -> float | None:
    if configured is not None:
        return configured
    raw = case.example.metadata.get(metadata_key)
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, int | float) or raw <= 0:
        raise ConfigurationError(f"example metadata {metadata_key!r} must be positive, got {raw!r}")
    return float(raw)


def _graded(observed: float, budget: float) -> float:
    """Efficiency score in (0, 1]: full credit within budget, ratio after."""
    if observed <= budget:
        return 1.0
    return budget / observed if observed > 0 else 0.0


def _result(
    evaluator: Evaluator,
    case: EvaluationCase,
    *,
    metric_label: str,
    observed: float,
    budget: float,
    unit: str,
    reason: str,
) -> EvaluationResult:
    within = observed <= budget
    evidence = [
        Evidence(kind="metric", description=f"Observed {metric_label}", data=observed),
        Evidence(kind="metric", description=f"Budget {metric_label}", data=budget),
    ]
    label = metric_label.capitalize()
    verdict = "is within" if within else "exceeds"
    explanation = f"{label} of {observed:g}{unit} {verdict} the budget of {budget:g}{unit}."
    return evaluator.result(
        case,
        score=_graded(observed, budget),
        passed=within,
        explanation=explanation,
        evidence=evidence,
        failure=None
        if within
        else FailureInfo(
            reason=reason,
            message=explanation,
            details={"observed": observed, "budget": budget, "unit": unit},
        ),
        metadata={"observed": observed, "budget": budget, "unit": unit},
    )


class LatencyBudgetEvaluator(Evaluator):
    """Compare observed wall-clock duration against a budget in milliseconds."""

    name = "performance.latency_budget"
    metric = "latency_ms"
    category = EvaluationCategory.PERFORMANCE
    description = "Execution duration stays within a millisecond budget."
    requires = frozenset({"duration_ms", "metadata.max_duration_ms"})

    def __init__(self, budget_ms: float | None = None) -> None:
        if budget_ms is not None and budget_ms <= 0:
            raise ConfigurationError("budget_ms must be positive")
        self._budget_ms = budget_ms

    def applies_to(self, case: EvaluationCase) -> bool:
        return (
            _budget(case, "max_duration_ms", self._budget_ms) is not None
            and case.duration_ms is not None
        )

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        budget = _budget(case, "max_duration_ms", self._budget_ms)
        observed = case.duration_ms
        if budget is None or observed is None:
            return None
        return _result(
            self,
            case,
            metric_label="latency",
            observed=observed,
            budget=budget,
            unit="ms",
            reason="latency_budget_exceeded",
        )


class TokenBudgetEvaluator(Evaluator):
    """Compare reported total token usage against a budget."""

    name = "performance.token_budget"
    metric = "total_tokens"
    category = EvaluationCategory.PERFORMANCE
    description = "Total token usage stays within a budget."
    requires = frozenset({"usage.total_tokens", "metadata.max_total_tokens"})

    def __init__(self, budget_tokens: int | None = None) -> None:
        if budget_tokens is not None and budget_tokens <= 0:
            raise ConfigurationError("budget_tokens must be positive")
        self._budget_tokens = float(budget_tokens) if budget_tokens is not None else None

    def applies_to(self, case: EvaluationCase) -> bool:
        return (
            _budget(case, "max_total_tokens", self._budget_tokens) is not None
            and case.usage.total_tokens is not None
        )

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        budget = _budget(case, "max_total_tokens", self._budget_tokens)
        observed = case.usage.total_tokens
        if budget is None or observed is None:
            return None
        return _result(
            self,
            case,
            metric_label="token usage",
            observed=float(observed),
            budget=budget,
            unit=" tokens",
            reason="token_budget_exceeded",
        )


class CostBudgetEvaluator(Evaluator):
    """Compare reported API cost in USD against a budget."""

    name = "performance.cost_budget"
    metric = "cost_usd"
    category = EvaluationCategory.PERFORMANCE
    description = "Estimated API cost stays within a budget."
    requires = frozenset({"usage.cost_usd", "metadata.max_cost_usd"})

    def __init__(self, budget_usd: float | None = None) -> None:
        if budget_usd is not None and budget_usd <= 0:
            raise ConfigurationError("budget_usd must be positive")
        self._budget_usd = budget_usd

    def applies_to(self, case: EvaluationCase) -> bool:
        return (
            _budget(case, "max_cost_usd", self._budget_usd) is not None
            and case.usage.cost_usd is not None
        )

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        budget = _budget(case, "max_cost_usd", self._budget_usd)
        observed = case.usage.cost_usd
        if budget is None or observed is None:
            return None
        return _result(
            self,
            case,
            metric_label="cost",
            observed=observed,
            budget=budget,
            unit=" USD",
            reason="cost_budget_exceeded",
        )
