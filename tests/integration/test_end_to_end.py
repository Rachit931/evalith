"""End-to-end integration tests: JSONL dataset to report artifacts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evalith import AgentRun, CallableAgent, Dataset, EvaluationSuite, Span, Usage
from evalith.datasets import load_jsonl
from evalith.evaluators import (
    ExactMatchEvaluator,
    LatencyBudgetEvaluator,
    StepBudgetEvaluator,
    TokenBudgetEvaluator,
    ToolSequenceEvaluator,
    ToolSuccessEvaluator,
)
from evalith.reporting import write_json, write_markdown

FIXTURES = Path(__file__).parent.parent / "fixtures"


@pytest.fixture
def dataset() -> Dataset:
    return load_jsonl(FIXTURES / "sample_dataset.jsonl")


def make_agent(answers: dict[str, str]) -> CallableAgent:
    async def run(task_input: str) -> AgentRun:
        output = answers[task_input]
        return AgentRun(
            output=output,
            spans=[
                Span.tool("search", arguments={"query": task_input}, result=output),
            ],
            usage=Usage(input_tokens=100, output_tokens=20, cost_usd=0.0005),
        )

    return CallableAgent(run, name="integration-agent")


def make_suite() -> EvaluationSuite:
    return EvaluationSuite(
        "integration",
        [
            ExactMatchEvaluator(),
            ToolSequenceEvaluator(),
            ToolSuccessEvaluator(),
            StepBudgetEvaluator(),
            LatencyBudgetEvaluator(),
            TokenBudgetEvaluator(),
        ],
    )


async def test_full_pipeline_produces_passing_report_and_artifacts(
    dataset: Dataset, tmp_path: Path
) -> None:
    agent = make_agent({"capital of France": "Paris", "capital of Italy": "Rome"})

    report = await make_suite().evaluate(dataset, agent, concurrency=2)

    assert report.total_examples == 2
    assert report.pass_rate == 1.0
    assert {metric.metric for metric in report.metrics} == {
        "exact_match",
        "tool_sequence",
        "tool_success",
        "step_budget",
        "latency_ms",
        "total_tokens",
    }
    assert all(example.results for example in report.examples)

    json_path = write_json(report, tmp_path / "artifacts" / "report.json")
    markdown_path = write_markdown(report, tmp_path / "artifacts" / "report.md")

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["suite"] == "integration"
    assert payload["summary"]["pass_rate"] == 1.0
    assert len(payload["examples"]) == 2

    markdown = markdown_path.read_text(encoding="utf-8")
    assert "No failing metrics were recorded." in markdown
    assert "| `total_tokens` | performance |" in markdown


async def test_pipeline_diagnoses_wrong_answers_and_tool_failures(
    dataset: Dataset, tmp_path: Path
) -> None:
    async def run(task_input: str) -> AgentRun:
        if task_input == "capital of Italy":
            return AgentRun(
                output="Milan",
                spans=[Span.tool("search", arguments={"query": task_input}, error="HTTP 500")],
                usage=Usage(input_tokens=80, output_tokens=10),
            )
        return AgentRun(
            output="Paris",
            spans=[Span.tool("search", arguments={"query": task_input}, result="Paris")],
            usage=Usage(input_tokens=80, output_tokens=10),
        )

    report = await make_suite().evaluate(dataset, CallableAgent(run, name="broken-agent"))

    failed = report.example("cap-it")
    assert failed is not None
    assert failed.passed is False
    reasons = {
        result.failure.reason for result in failed.failed_results if result.failure is not None
    }
    assert {"output_mismatch", "tool_call_failed"} <= reasons

    passed = report.example("cap-fr")
    assert passed is not None
    assert passed.passed is True
    assert report.pass_rate == pytest.approx(0.5)

    markdown_path = write_markdown(report, tmp_path / "report.md")
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "`cap-it` · **exact_match** · `output_mismatch`" in markdown
    assert "`cap-it` · **tool_success** · `tool_call_failed`" in markdown
