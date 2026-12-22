"""Evaluation engine.

The engine owns orchestration: it executes an agent once per dataset example,
assembles a :class:`~evalith.core.trace.Trace`, applies the suite's evaluators,
and aggregates everything into an :class:`~evalith.core.result.EvaluationReport`.

Trace collection and evaluation are separate concerns. The engine is the only
place that knows both, so evaluators stay pure functions of a case.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from evalith.core.agent import Agent, AgentRun
from evalith.core.dataset import Dataset, Example
from evalith.core.exceptions import EvaluationError
from evalith.core.result import (
    EvaluationCategory,
    EvaluationReport,
    EvaluationResult,
    Evidence,
    ExampleResult,
    FailureInfo,
)
from evalith.core.trace import Trace, TraceStatus, utc_now
from evalith.evaluators.base import EvaluationCase, Evaluator, preview

__all__ = ["EvaluationSuite"]


def _trace_from_run(
    run: AgentRun,
    example: Example,
    *,
    agent_name: str,
    agent_version: str | None,
    started_at: datetime,
    ended_at: datetime,
    duration_ms: float,
) -> Trace:
    return Trace(
        example_id=example.id,
        agent_name=agent_name,
        agent_version=agent_version,
        input=example.input,
        expected_output=example.expected_output,
        output=run.output,
        spans=run.spans,
        usage=run.usage,
        started_at=started_at,
        ended_at=ended_at,
        duration_ms=duration_ms,
        metadata=run.metadata,
    )


def _failed_trace(
    example: Example,
    exc: Exception,
    *,
    agent_name: str,
    started_at: datetime,
    ended_at: datetime,
    duration_ms: float,
) -> Trace:
    return Trace(
        example_id=example.id,
        agent_name=agent_name,
        input=example.input,
        expected_output=example.expected_output,
        status=TraceStatus.FAILURE,
        error=f"{type(exc).__name__}: {exc}",
        started_at=started_at,
        ended_at=ended_at,
        duration_ms=duration_ms,
        metadata={"exception_type": type(exc).__name__},
    )


class EvaluationSuite:
    """A named set of evaluators that can be run against a dataset."""

    def __init__(
        self,
        name: str,
        evaluators: Sequence[Evaluator],
        *,
        description: str | None = None,
        fail_fast: bool = False,
    ) -> None:
        if not name:
            raise EvaluationError("suite name must not be empty")
        if not evaluators:
            raise EvaluationError("a suite requires at least one evaluator")
        self.name = name
        self.description = description
        self.fail_fast = fail_fast
        self._evaluators = tuple(evaluators)

    @property
    def evaluators(self) -> tuple[Evaluator, ...]:
        """Evaluators in the order they are applied."""
        return self._evaluators

    async def evaluate(
        self,
        dataset: Dataset,
        agent: Agent,
        *,
        concurrency: int = 1,
        metadata: dict[str, Any] | None = None,
    ) -> EvaluationReport:
        """Execute ``agent`` on every example and evaluate the resulting traces.

        ``concurrency`` bounds the number of in-flight agent executions. Results
        are always returned in dataset order regardless of concurrency.
        """
        if concurrency < 1:
            raise EvaluationError("concurrency must be at least 1")

        started_at = utc_now()
        started = time.perf_counter()
        semaphore = asyncio.Semaphore(concurrency)

        async def run_one(example: Example) -> ExampleResult:
            async with semaphore:
                return await self._evaluate_example(example, agent)

        results = list(await asyncio.gather(*(run_one(example) for example in dataset)))
        ended_at = utc_now()

        return EvaluationReport(
            suite=self.name,
            examples=results,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=(time.perf_counter() - started) * 1000.0,
            metadata={
                "dataset": dataset.name,
                "agent": getattr(agent, "name", type(agent).__name__),
                "evaluators": [evaluator.name for evaluator in self._evaluators],
                "concurrency": concurrency,
                **(metadata or {}),
            },
        )

    def evaluate_sync(
        self,
        dataset: Dataset,
        agent: Agent,
        *,
        concurrency: int = 1,
        metadata: dict[str, Any] | None = None,
    ) -> EvaluationReport:
        """Blocking convenience wrapper around :meth:`evaluate`."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(
                self.evaluate(dataset, agent, concurrency=concurrency, metadata=metadata)
            )
        raise EvaluationError(
            "evaluate_sync() cannot be used inside a running event loop; await evaluate() instead"
        )

    async def _evaluate_example(self, example: Example, agent: Agent) -> ExampleResult:
        agent_name = getattr(agent, "name", type(agent).__name__)
        agent_version = getattr(agent, "version", None)

        started_at = utc_now()
        started = time.perf_counter()
        try:
            run = await agent.run(example.input)
        except Exception as exc:
            trace = _failed_trace(
                example,
                exc,
                agent_name=agent_name,
                started_at=started_at,
                ended_at=utc_now(),
                duration_ms=(time.perf_counter() - started) * 1000.0,
            )
            result = ExampleResult(
                example_id=example.id,
                trace=trace,
                results=[
                    EvaluationResult(
                        evaluator="engine.agent_execution",
                        metric="agent_execution",
                        category=EvaluationCategory.RELIABILITY,
                        score=0.0,
                        passed=False,
                        explanation=f"The agent raised {type(exc).__name__} during execution.",
                        evidence=[Evidence(kind="exception", data=preview(exc))],
                        failure=FailureInfo(
                            reason="agent_execution_error",
                            message=str(exc),
                            details={"exception_type": type(exc).__name__},
                        ),
                    )
                ],
            )
            if self.fail_fast:
                raise EvaluationError(
                    f"example {example.id!r} failed: agent raised {type(exc).__name__}"
                ) from exc
            return result

        trace = _trace_from_run(
            run,
            example,
            agent_name=agent_name,
            agent_version=agent_version,
            started_at=started_at,
            ended_at=utc_now(),
            duration_ms=(time.perf_counter() - started) * 1000.0,
        )
        return ExampleResult(
            example_id=example.id,
            trace=trace,
            results=await self._apply_evaluators(EvaluationCase(example=example, trace=trace)),
        )

    async def _apply_evaluators(self, case: EvaluationCase) -> list[EvaluationResult]:
        results: list[EvaluationResult] = []
        for evaluator in self._evaluators:
            try:
                if not evaluator.applies_to(case):
                    continue
                result = await evaluator.evaluate(case)
            except Exception as exc:
                results.append(
                    EvaluationResult(
                        evaluator=evaluator.name,
                        metric=evaluator.metric,
                        category=evaluator.category,
                        passed=None,
                        explanation=f"Evaluator raised {type(exc).__name__}: {exc}",
                        failure=FailureInfo(
                            reason="evaluator_error",
                            message=str(exc),
                            details={"exception_type": type(exc).__name__},
                        ),
                    )
                )
                continue
            if result is not None:
                results.append(result)
        return results
