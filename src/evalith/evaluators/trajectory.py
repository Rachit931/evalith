"""Trajectory evaluators: was the path to the result reasonable?

These metrics are deterministic structural checks. They detect wasted steps and
obvious retry loops, not semantic plan quality. Plan adherence, decision quality,
and step-efficiency scoring that needs a judge are planned.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from evalith.core.exceptions import ConfigurationError
from evalith.core.result import EvaluationCategory, EvaluationResult, Evidence, FailureInfo
from evalith.evaluators.base import EvaluationCase, Evaluator

__all__ = ["LoopDetectionEvaluator", "StepBudgetEvaluator"]


def _positive_number(value: Any, *, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
        raise ConfigurationError(f"{label} must be a positive number, got {value!r}")
    return float(value)


class StepBudgetEvaluator(Evaluator):
    """Check the execution step count against a budget.

    The budget comes from the constructor or from example metadata
    ``max_steps``. The score is graded: 1.0 within budget, otherwise
    ``budget / steps``, so severe overruns rank worse than slight ones.
    """

    name = "trajectory.step_budget"
    metric = "step_budget"
    category = EvaluationCategory.TRAJECTORY
    description = "Execution stays within an allowed number of spans."
    requires = frozenset({"spans", "metadata.max_steps"})

    def __init__(self, max_steps: int | None = None) -> None:
        if max_steps is not None:
            max_steps = int(_positive_number(max_steps, label="max_steps"))
        self._max_steps = max_steps

    def _budget(self, case: EvaluationCase) -> int | None:
        if self._max_steps is not None:
            return self._max_steps
        raw = case.example.metadata.get("max_steps")
        if raw is None:
            return None
        return int(_positive_number(raw, label="example metadata 'max_steps'"))

    def applies_to(self, case: EvaluationCase) -> bool:
        return self._budget(case) is not None

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        budget = self._budget(case)
        if budget is None:
            return None
        steps = case.trace.step_count
        within = steps <= budget
        evidence = [
            Evidence(kind="metric", description="Observed steps", data=steps),
            Evidence(kind="metric", description="Step budget", data=budget),
        ]
        if within:
            return self.result(
                case,
                score=1.0,
                passed=True,
                explanation=f"Execution used {steps} of {budget} allowed steps.",
                evidence=evidence,
                metadata={"steps": steps, "budget": budget},
            )
        return self.result(
            case,
            score=budget / steps if steps else 0.0,
            passed=False,
            explanation=f"Execution used {steps} steps, exceeding the budget of {budget}.",
            evidence=evidence,
            failure=FailureInfo(
                reason="step_budget_exceeded",
                message="The agent took more steps than allowed.",
                details={"steps": steps, "budget": budget, "over_by": steps - budget},
            ),
            metadata={"steps": steps, "budget": budget},
        )


class LoopDetectionEvaluator(Evaluator):
    """Detect repeated identical consecutive tool calls.

    A signature is a tool name plus its canonical JSON arguments. The evaluator
    flags runs of the same signature longer than ``max_repeats`` (default 3), the
    usual symptom of an agent retrying without changing its approach.
    """

    name = "trajectory.loop_detection"
    metric = "no_tool_loops"
    category = EvaluationCategory.TRAJECTORY
    description = "No tool call is repeated identically beyond the allowed threshold."
    requires = frozenset({"tool_calls", "metadata.max_tool_repeats"})

    def __init__(self, max_repeats: int = 3) -> None:
        self._max_repeats = int(_positive_number(max_repeats, label="max_repeats"))
        if self._max_repeats < 2:
            raise ConfigurationError("max_repeats must be at least 2")

    def _threshold(self, case: EvaluationCase) -> int:
        raw = case.example.metadata.get("max_tool_repeats")
        if raw is None:
            return self._max_repeats
        threshold = int(_positive_number(raw, label="example metadata 'max_tool_repeats'"))
        if threshold < 2:
            raise ConfigurationError("example metadata 'max_tool_repeats' must be at least 2")
        return threshold

    def applies_to(self, case: EvaluationCase) -> bool:
        return bool(case.tool_calls)

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        calls = case.tool_calls
        if not calls:
            return None
        threshold = self._threshold(case)
        signatures = [_signature(call.name, call.arguments) for call in calls]

        longest, longest_signature, current, previous = 1, signatures[0], 1, signatures[0]
        for signature in signatures[1:]:
            current = current + 1 if signature == previous else 1
            if current > longest:
                longest, longest_signature = current, signature
            previous = signature

        evidence = [
            Evidence(
                kind="tool_call",
                description="Tool call signatures in order",
                data=signatures,
            ),
            Evidence(
                kind="metric",
                description="Longest consecutive repetition",
                data={"signature": longest_signature, "count": longest, "threshold": threshold},
            ),
        ]
        if longest <= threshold:
            return self.result(
                case,
                score=1.0,
                passed=True,
                explanation=(
                    f"Longest consecutive repetition was {longest}, "
                    f"within the threshold of {threshold}."
                ),
                evidence=evidence,
                metadata={"max_repeat_run": longest, "threshold": threshold},
            )
        return self.result(
            case,
            score=0.0,
            passed=False,
            explanation=(
                f"Tool call {longest_signature} repeated {longest} times consecutively, "
                f"above the threshold of {threshold}."
            ),
            evidence=evidence,
            failure=FailureInfo(
                reason="repeated_tool_calls",
                message="The agent appears to be stuck retrying an identical tool call.",
                details={
                    "signature": longest_signature,
                    "repeats": longest,
                    "threshold": threshold,
                },
            ),
            metadata={"max_repeat_run": longest, "threshold": threshold},
        )


def _signature(name: str, arguments: Mapping[str, Any]) -> str:
    return f"{name}({json.dumps(arguments, sort_keys=True, default=str)})"
