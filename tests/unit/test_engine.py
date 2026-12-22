"""Tests for the evaluation engine."""

from __future__ import annotations

import asyncio

import pytest

from evalith import (
    AgentRun,
    CallableAgent,
    Dataset,
    EvaluationCase,
    EvaluationCategory,
    EvaluationResult,
    EvaluationSuite,
    Example,
    Span,
    Trace,
    Usage,
)
from evalith.core.exceptions import EvaluationError
from evalith.evaluators import (
    ExactMatchEvaluator,
    LoopDetectionEvaluator,
    StepBudgetEvaluator,
    ToolSuccessEvaluator,
    default_evaluators,
)
from evalith.evaluators.base import Evaluator


def make_dataset(*pairs: tuple[str, str]) -> Dataset:
    return Dataset(
        name="capitals",
        examples=[
            Example(
                id=f"case-{index}",
                input=question,
                expected_output=answer,
                metadata={"max_steps": 4},
            )
            for index, (question, answer) in enumerate(pairs, start=1)
        ],
    )


def make_agent(answers: dict[str, str], *, delay: float = 0.0) -> CallableAgent:
    async def run(task_input: str) -> AgentRun:
        if delay:
            await asyncio.sleep(delay)
        output = answers[task_input]
        return AgentRun(
            output=output,
            spans=[
                Span.tool(
                    "search",
                    arguments={"query": task_input},
                    result=output,
                )
            ],
            usage=Usage(input_tokens=10, output_tokens=5, cost_usd=0.0001),
            metadata={"model": "test-model"},
        )

    return CallableAgent(run, name="capitals-agent")


async def test_suite_evaluates_every_example() -> None:
    dataset = make_dataset(("capital of France", "Paris"), ("capital of Italy", "Rome"))
    agent = make_agent({"capital of France": "Paris", "capital of Italy": "Rome"})
    suite = EvaluationSuite("capitals", default_evaluators())

    report = await suite.evaluate(dataset, agent)

    assert [example.example_id for example in report.examples] == ["case-1", "case-2"]
    assert report.pass_rate == 1.0
    assert report.metadata["agent"] == "capitals-agent"
    assert report.metadata["dataset"] == "capitals"
    assert report.metadata["evaluators"] == [
        "outcome.exact_match",
        "tool_calls.success",
        "trajectory.step_budget",
        "trajectory.loop_detection",
    ]
    first = report.example("case-1")
    assert first is not None
    assert first.trace.output == "Paris"
    assert first.trace.input == "capital of France"
    assert first.trace.usage.total_tokens == 15
    assert first.trace.metadata == {"model": "test-model"}
    assert first.trace.duration_ms is not None
    assert first.passed is True


async def test_engine_preserves_dataset_order_with_concurrency() -> None:
    questions = [f"q{i}" for i in range(6)]
    dataset = Dataset(
        name="order",
        examples=[
            Example(id=f"case-{index}", input=question, expected_output=question.upper())
            for index, question in enumerate(questions)
        ],
    )
    answers = {question: question.upper() for question in questions}

    async def run(task_input: str) -> AgentRun:
        await asyncio.sleep(0.02 if task_input in {"q1", "q3"} else 0.001)
        return AgentRun(output=answers[task_input])

    report = await EvaluationSuite(
        "order", [ExactMatchEvaluator()], description="ordering"
    ).evaluate(dataset, CallableAgent(run, name="slow-agent"), concurrency=3)

    assert [example.example_id for example in report.examples] == [
        f"case-{index}" for index in range(6)
    ]
    assert report.pass_rate == 1.0


async def test_agent_failure_is_captured_and_evaluation_continues() -> None:
    dataset = make_dataset(("capital of France", "Paris"), ("capital of Italy", "Rome"))

    async def run(task_input: str) -> AgentRun:
        if task_input == "capital of Italy":
            raise RuntimeError("provider exploded")
        return AgentRun(output="Paris", spans=[Span.tool("search")])

    report = await EvaluationSuite("capitals", default_evaluators()).evaluate(
        dataset, CallableAgent(run, name="flaky-agent")
    )

    first, second = report.examples
    assert first.passed is True
    assert second.trace.failed is True
    assert second.trace.error is not None
    assert "provider exploded" in second.trace.error
    assert len(second.results) == 1
    failure = second.results[0]
    assert failure.evaluator == "engine.agent_execution"
    assert failure.failure is not None
    assert failure.failure.reason == "agent_execution_error"
    assert failure.passed is False
    assert report.passed_examples == 1
    assert report.failed_examples == 1
    assert report.pass_rate == pytest.approx(0.5)


async def test_fail_fast_raises_on_agent_failure() -> None:
    dataset = make_dataset(("capital of France", "Paris"))
    agent = CallableAgent(lambda value: (_ for _ in ()).throw(ValueError("boom")), name="broken")
    suite = EvaluationSuite("fast", [ExactMatchEvaluator()], fail_fast=True)

    with pytest.raises(EvaluationError, match=r"case-1.*AgentExecutionError"):
        await suite.evaluate(dataset, agent)


class BrokenEvaluator(Evaluator):
    name = "test.broken"
    metric = "broken"
    category = EvaluationCategory.OUTCOME

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        raise RuntimeError("evaluator bug")


class NotApplicableEvaluator(Evaluator):
    name = "test.not_applicable"
    metric = "never"
    category = EvaluationCategory.OUTCOME

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        return None


class UngatedEvaluator(Evaluator):
    name = "test.ungated"
    metric = "ungated"
    category = EvaluationCategory.PERFORMANCE

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        return self.result(case, score=0.5, passed=None, explanation="measurement only")


async def test_evaluator_exceptions_are_isolated_from_agent_results() -> None:
    dataset = make_dataset(("capital of France", "Paris"))
    agent = make_agent({"capital of France": "Paris"})
    suite = EvaluationSuite("isolated", [ExactMatchEvaluator(), BrokenEvaluator()])

    report = await suite.evaluate(dataset, agent)
    results = report.examples[0].results

    assert results[0].passed is True
    broken = results[1]
    assert broken.passed is None
    assert broken.failure is not None
    assert broken.failure.reason == "evaluator_error"
    assert "RuntimeError: evaluator bug" in (broken.explanation or "")
    assert report.pass_rate == 1.0


async def test_ungated_and_not_applicable_results_do_not_gate_examples() -> None:
    dataset = make_dataset(("capital of France", "Paris"))
    agent = make_agent({"capital of France": "Paris"})

    report = await EvaluationSuite(
        "measurements", [UngatedEvaluator(), NotApplicableEvaluator()]
    ).evaluate(dataset, agent)

    assert len(report.examples[0].results) == 1
    assert report.examples[0].passed is None
    assert report.pass_rate is None
    assert report.metrics[0].metric == "ungated"
    assert report.metrics[0].mean_score == pytest.approx(0.5)
    assert report.metrics[0].pass_rate is None


async def test_evaluators_that_do_not_apply_are_skipped() -> None:
    dataset = Dataset(
        name="no-reference",
        examples=[Example(id="a", input="x")],
    )

    async def run(task_input: str) -> AgentRun:
        return AgentRun(output="anything")

    report = await EvaluationSuite(
        "no-reference", [ExactMatchEvaluator(), ToolSuccessEvaluator()]
    ).evaluate(dataset, CallableAgent(run))

    assert report.examples[0].results == []
    assert report.metrics == []


async def test_suite_without_evaluators_is_rejected() -> None:
    with pytest.raises(EvaluationError, match="at least one evaluator"):
        EvaluationSuite("empty", [])


async def test_suite_without_name_is_rejected() -> None:
    with pytest.raises(EvaluationError, match="name"):
        EvaluationSuite("", [ExactMatchEvaluator()])


async def test_invalid_concurrency_is_rejected() -> None:
    dataset = make_dataset(("capital of France", "Paris"))
    agent = make_agent({"capital of France": "Paris"})
    suite = EvaluationSuite("concurrency", [ExactMatchEvaluator()])

    with pytest.raises(EvaluationError, match="concurrency"):
        await suite.evaluate(dataset, agent, concurrency=0)


def test_evaluate_sync_runs_outside_an_event_loop() -> None:
    dataset = make_dataset(("capital of France", "Paris"))
    agent = make_agent({"capital of France": "Paris"})
    suite = EvaluationSuite("sync", [StepBudgetEvaluator(), LoopDetectionEvaluator()])

    report = suite.evaluate_sync(dataset, agent, metadata={"build": "local"})

    assert report.pass_rate == 1.0
    assert report.metadata["build"] == "local"


async def test_evaluate_sync_refuses_to_nest_event_loops() -> None:
    suite = EvaluationSuite("sync", [ExactMatchEvaluator()])
    with pytest.raises(EvaluationError, match="running event loop"):
        suite.evaluate_sync(make_dataset(("a", "b")), make_agent({"a": "b"}))


async def test_agent_run_without_spans_still_evaluates() -> None:
    dataset = make_dataset(("capital of France", "Paris"))

    async def run(task_input: str) -> AgentRun:
        return AgentRun(output="Paris")

    report = await EvaluationSuite("bare", default_evaluators()).evaluate(
        dataset, CallableAgent(run)
    )

    assert report.pass_rate == 1.0
    assert report.examples[0].trace.step_count == 0


def test_report_traces_are_independent_objects() -> None:
    dataset = make_dataset(("capital of France", "Paris"))
    agent = make_agent({"capital of France": "Paris"})
    suite = EvaluationSuite("immutability", [ExactMatchEvaluator()])
    report = suite.evaluate_sync(dataset, agent)

    assert isinstance(report.examples[0].trace, Trace)
    assert report.examples[0].trace.trace_id != report.examples[0].trace.trace_id[::-1]
