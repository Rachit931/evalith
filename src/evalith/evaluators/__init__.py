"""Built-in evaluators.

Only deterministic evaluators ship today. LLM-as-a-judge and semantic metrics
are planned; see ``docs/roadmap.md``.
"""

from __future__ import annotations

from evalith.evaluators.base import EvaluationCase, Evaluator, preview
from evalith.evaluators.outcome import ContainsExpectedEvaluator, ExactMatchEvaluator
from evalith.evaluators.performance import (
    CostBudgetEvaluator,
    LatencyBudgetEvaluator,
    TokenBudgetEvaluator,
)
from evalith.evaluators.tool_calls import (
    ToolArgumentsEvaluator,
    ToolSequenceEvaluator,
    ToolSuccessEvaluator,
)
from evalith.evaluators.trajectory import LoopDetectionEvaluator, StepBudgetEvaluator

__all__ = [
    "ContainsExpectedEvaluator",
    "CostBudgetEvaluator",
    "EvaluationCase",
    "Evaluator",
    "ExactMatchEvaluator",
    "LatencyBudgetEvaluator",
    "LoopDetectionEvaluator",
    "StepBudgetEvaluator",
    "TokenBudgetEvaluator",
    "ToolArgumentsEvaluator",
    "ToolSequenceEvaluator",
    "ToolSuccessEvaluator",
    "default_evaluators",
    "preview",
]


def default_evaluators() -> tuple[Evaluator, ...]:
    """A conservative starting suite.

    Includes metrics that need no extra configuration beyond example metadata:
    exact-match outcome, tool success, step budget, and loop detection. Budget
    metrics are excluded because they require explicit thresholds.
    """
    return (
        ExactMatchEvaluator(),
        ToolSuccessEvaluator(),
        StepBudgetEvaluator(),
        LoopDetectionEvaluator(),
    )
