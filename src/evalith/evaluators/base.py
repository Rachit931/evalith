"""Evaluator abstraction.

An evaluator inspects one :class:`EvaluationCase` (a dataset example plus its
trace) and returns an :class:`EvaluationResult`, or ``None`` when it does not
apply to that case. Evaluators are async so that LLM-as-a-judge implementations
can await provider calls without changing the engine.
"""

from __future__ import annotations

import inspect
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar

from evalith.core.dataset import Example
from evalith.core.result import (
    EvaluationCategory,
    EvaluationResult,
    Evidence,
    FailureInfo,
)
from evalith.core.trace import ToolCall, Trace, Usage

__all__ = ["EvaluationCase", "Evaluator", "preview"]

_MAX_PREVIEW = 300


def preview(value: Any, limit: int = _MAX_PREVIEW) -> str:
    """Render a value for evidence or an explanation, truncated for readability."""
    if isinstance(value, str):
        text = value
    else:
        try:
            text = repr(value)
        except Exception:  # pragma: no cover - defensive for exotic objects
            text = f"<unrepresentable {type(value).__name__}>"
    if len(text) > limit:
        return text[: limit - 1] + "…"
    return text


@dataclass(frozen=True, slots=True)
class EvaluationCase:
    """The unit of analysis handed to an evaluator."""

    example: Example
    trace: Trace

    @property
    def output(self) -> Any:
        """Final agent output."""
        return self.trace.output

    @property
    def expected_output(self) -> Any:
        """Reference output from the example, if any."""
        return self.example.expected_output

    @property
    def tool_calls(self) -> list[ToolCall]:
        """Tool calls in execution order."""
        return self.trace.tool_calls

    @property
    def usage(self) -> Usage:
        """Token and cost accounting reported by the agent."""
        return self.trace.usage

    @property
    def duration_ms(self) -> float | None:
        """Observed execution duration in milliseconds."""
        return self.trace.elapsed_ms


class Evaluator(ABC):
    """Base class for all evaluators.

    Subclasses define ``name`` (unique, dotted identifier), ``metric`` (the
    reported metric name, which may be shared across configurations), and
    ``category``. ``requires`` documents which trace fields the evaluator reads.
    """

    name: ClassVar[str]
    metric: ClassVar[str]
    category: ClassVar[EvaluationCategory]
    description: ClassVar[str] = ""
    requires: ClassVar[frozenset[str]] = frozenset()

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if inspect.isabstract(cls):
            return
        for attribute in ("name", "metric", "category"):
            if not getattr(cls, attribute, None):
                raise TypeError(f"{cls.__name__} must define a non-empty {attribute!r}")

    def applies_to(self, case: EvaluationCase) -> bool:
        """Whether this evaluator can meaningfully score ``case``.

        Return ``False`` rather than scoring impossible cases, so missing data
        is not silently reported as failure.
        """
        return True

    @abstractmethod
    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        """Score ``case``, or return ``None`` if it cannot be evaluated."""
        raise NotImplementedError

    def result(
        self,
        case: EvaluationCase,
        *,
        score: float | None = None,
        passed: bool | None = None,
        explanation: str | None = None,
        evidence: list[Evidence] | None = None,
        failure: FailureInfo | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> EvaluationResult:
        """Build a result tagged with this evaluator's identity."""
        return EvaluationResult(
            evaluator=self.name,
            metric=self.metric,
            category=self.category,
            score=score,
            passed=passed,
            explanation=explanation,
            evidence=evidence or [],
            failure=failure,
            metadata=metadata or {},
        )
