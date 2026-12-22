"""Runnable end-to-end example using only Evalith and the standard library.

Run from the repository root after installing the package:

    pip install -e ".[dev]"
    python examples/basic_evaluation.py

The third dataset case is intentionally wrong so the report shows a diagnosed
failure rather than only passing metrics.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from evalith import AgentRun, CallableAgent, EvaluationSuite, Span, Usage
from evalith.datasets import load_jsonl
from evalith.evaluators import (
    ExactMatchEvaluator,
    LatencyBudgetEvaluator,
    StepBudgetEvaluator,
    TokenBudgetEvaluator,
    ToolArgumentsEvaluator,
    ToolSequenceEvaluator,
    ToolSuccessEvaluator,
)
from evalith.reporting import to_markdown, write_json, write_markdown

DATA = Path(__file__).parent / "data" / "smoke.jsonl"
ARTIFACTS = Path(__file__).parent.parent / "evalith-artifacts"


async def demo_agent(task_input: str) -> AgentRun:
    """Stand-in agent: one fake search call, deterministic output."""
    result = f"results for {task_input}"
    return AgentRun(
        output=f"Answer: {result}",
        spans=[Span.tool("search", arguments={"query": task_input}, result=result)],
        usage=Usage(input_tokens=120, output_tokens=24, cost_usd=0.0004),
    )


async def main() -> None:
    dataset = load_jsonl(DATA, name="smoke")
    suite = EvaluationSuite(
        "smoke-suite",
        [
            ExactMatchEvaluator(),
            ToolSequenceEvaluator(),
            ToolArgumentsEvaluator(),
            ToolSuccessEvaluator(),
            StepBudgetEvaluator(),
            LatencyBudgetEvaluator(),
            TokenBudgetEvaluator(),
        ],
        description="Minimal deterministic example suite.",
    )
    report = await suite.evaluate(dataset, CallableAgent(demo_agent, name="demo-agent"))

    print(to_markdown(report))

    json_path = write_json(report, ARTIFACTS / "smoke.json")
    markdown_path = write_markdown(report, ARTIFACTS / "smoke.md")
    print(f"Wrote {json_path} and {markdown_path}")


if __name__ == "__main__":
    asyncio.run(main())
