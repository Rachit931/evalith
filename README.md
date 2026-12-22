# Evalith

**Evaluate. Understand. Improve.**

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Status: pre-alpha](https://img.shields.io/badge/status-pre--alpha-orange.svg)](docs/roadmap.md)
[![CI](https://github.com/Rachit931/evalith/actions/workflows/tests.yml/badge.svg)](https://github.com/Rachit931/evalith/actions/workflows/tests.yml)

Evalith is an open-source, modular evaluation framework for testing,
benchmarking, diagnosing, and improving AI agents. It evaluates both **what** an
agent produces and **how** it reaches that result, using outcome checks,
execution-trajectory analysis, tool-call verification, reliability testing, and
performance monitoring.

> **Project status: pre-alpha, under active development.**
> The foundational abstractions, deterministic evaluators, and evaluation engine
> are implemented and tested. LLM-as-a-judge evaluators, framework adapters,
> benchmarking, and reliability aggregation are planned but **not implemented**.
> See [Implemented vs planned](#implemented-vs-planned). The API may change
> between `0.x` releases. Evalith is not production-ready.

---

## Table of contents

- [Why agent evaluation is different](#why-agent-evaluation-is-different)
- [Motivation](#motivation)
- [Vision](#vision)
- [Key features](#key-features)
- [Evaluation categories](#evaluation-categories)
- [Architecture overview](#architecture-overview)
- [Repository structure](#repository-structure)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Execution traces](#execution-traces)
- [Evaluation workflow](#evaluation-workflow)
- [Implemented vs planned](#implemented-vs-planned)
- [Integrations](#integrations)
- [Technology stack](#technology-stack)
- [Development setup](#development-setup)
- [Configuration](#configuration)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)
- [Acknowledgements](#acknowledgements)

---

## Why agent evaluation is different

Evaluating an LLM application is often reduced to comparing two strings. That is
insufficient for agents.

An agent plans, reasons, selects tools, supplies arguments, observes results,
maintains state, retries, and only then produces a final answer. Two runs can
return the same answer while one followed a correct, efficient path and the
other hallucinated a tool result, ignored an error, or looped until a timeout.
Conversely, a sound trajectory can end in a wrong answer because of one bad
final step.

Practical consequences:

- **Outcome-only metrics hide process failures.** An agent can guess the right
  answer from a lucky shortcut, or do everything right and still fail on a
  formatting detail.
- **Tool use is part of correctness.** Selecting the wrong tool, passing wrong
  arguments, or ignoring a tool error changes whether the task was actually
  completed.
- **Agents are stochastic and stateful.** One passing run is not evidence of
  reliability; variance across repeated runs and input variations matters.
- **Cost and latency are first-class quality attributes.** A correct agent that
  takes 40 steps and 200k tokens is often not deployable.
- **Failures need diagnosis, not just scores.** "0.62" is not actionable;
  "failed because the search tool was called with the wrong date format in 7 of
  40 cases" is.

Evalith is built around those distinctions: a structured execution trace, a
common evaluator interface, and results that always carry evidence.

## Motivation

Teams building agents currently assemble ad hoc scripts, copy benchmark harnesses,
and couple evaluation logic to one framework's callback system. That produces
results that are hard to reproduce, hard to compare across agent versions, and
hard to trust.

Evalith aims to provide a small, well-defined core:

1. A **framework-independent trace schema** for agent executions.
2. A **dataset abstraction** with explicit expectations.
3. An **evaluator abstraction** that supports deterministic checks today and
   judge-based checks later, without changing the engine.
4. **Structured, evidence-backed results** that can be compared between runs.
5. **Reporting** that a human or CI pipeline can consume.

The project intentionally does not bundle an agent runtime, an LLM SDK, or a
tracing backend. Those belong in adapters and integrations, so the core stays
small and stable.

## Vision

Evalith should become shared evaluation infrastructure for agents: a place where
an agent built with any framework can be executed against a versioned dataset,
scored on outcomes and process, diagnosed when it fails, and compared against
previous versions with confidence.

That requires reproducibility (pinned datasets, recorded configuration, stable
schemas), transparency (evidence for every score), and extensibility (plugins
for evaluators, adapters, and reporters) rather than a monolith.

## Key features

### Implemented

- **Typed execution traces.** `Trace`, `Span`, `ToolCall`, and `Usage` models
  capture inputs, outputs, ordered and hierarchical spans, tool arguments and
  results, timestamps, durations, errors, token usage, cost, and metadata.
- **Framework-independent agent protocol.** Any object with `name` and
  `async run(input) -> AgentRun` can be evaluated; `CallableAgent` adapts plain
  functions, sync or async.
- **Dataset model and JSONL loader.** Unique-id validation, tags, metadata, and
  line-numbered load errors.
- **Evaluation engine.** Runs an agent over a dataset with bounded concurrency,
  captures agent exceptions as failed traces, isolates evaluator crashes, and
  returns an ordered `EvaluationReport`.
- **Deterministic evaluators** for outcomes, tool calls, trajectory shape, and
  performance budgets (see the table below).
- **Structured results.** Every result carries evaluator name, metric, category,
  score, optional pass/fail, explanation, evidence, failure reason, and metadata.
- **Reporting.** JSON artifacts with metric summaries, plus human-readable
  Markdown.
- **Adapter seam.** A runtime-checkable adapter protocol and registry for future
  framework integrations.
- **Quality gates.** Strict typing, Ruff, pytest with branch coverage, and a
  GitHub Actions workflow.

### Not implemented yet

- LLM-as-a-judge evaluators and semantic similarity metrics.
- Framework adapters for LangGraph, LangChain, Pydantic AI, or the OpenAI Agents
  SDK.
- Reliability metrics computed across repeated runs (`n` replicates, variance,
  flake detection).
- Benchmark suites, regression comparison between reports, and CI annotations.
- A CLI, a plugin entry-point system, and observability exporters.
- Any claim of production readiness.

## Evaluation categories

Evalith organises metrics into five categories.

| Category | Question it answers | Implemented metrics |
| --- | --- | --- |
| **Outcome** | Did the agent produce the right result? | `exact_match`, `contains` |
| **Trajectory** | Was the path to the result reasonable? | `step_budget`, `no_tool_loops` |
| **Tool calls** | Were the right tools used correctly? | `tool_sequence`, `tool_arguments`, `tool_success` |
| **Reliability** | Is behaviour consistent across runs? | _planned_ |
| **Performance** | What did the run cost? | `latency_ms`, `total_tokens`, `cost_usd` budgets |

### Built-in deterministic evaluators

| Evaluator | Metric | Checks |
| --- | --- | --- |
| `ExactMatchEvaluator` | `exact_match` | Normalised output equals the reference output. |
| `ContainsExpectedEvaluator` | `contains` | Normalised output contains the reference content. |
| `ToolSequenceEvaluator` | `tool_sequence` | Expected tools were called, in order by default. |
| `ToolArgumentsEvaluator` | `tool_arguments` | Called tools received the required argument values. |
| `ToolSuccessEvaluator` | `tool_success` | No tool call returned an execution error. |
| `StepBudgetEvaluator` | `step_budget` | Span count is within an allowed budget. |
| `LoopDetectionEvaluator` | `no_tool_loops` | No identical tool call repeats beyond a threshold. |
| `LatencyBudgetEvaluator` | `latency_ms` | Wall-clock duration is within budget. |
| `TokenBudgetEvaluator` | `total_tokens` | Reported token usage is within budget. |
| `CostBudgetEvaluator` | `cost_usd` | Reported API cost is within budget. |

Budgets are explicit: an evaluator with no configured threshold (constructor
argument or example metadata) does not apply, and missing usage data is never
scored as good performance. See
[`docs/evaluation-methodology.md`](docs/evaluation-methodology.md) for the exact
scoring rules and their limitations.

## Architecture overview

Evalith separates **collection** from **evaluation**:

- **Collection** produces a `Trace`: the agent's input, output, spans, tool
  calls, usage, and errors.
- **Evaluation** consumes a `Dataset` plus traces and produces
  `EvaluationResult` objects, aggregated into an `EvaluationReport`.

```mermaid
flowchart TD
    subgraph Collection
        AG[Agent under test] --> AD[Adapter or native AgentRun]
        AD --> TR[Trace with spans, tool calls, usage]
    end
    subgraph Evaluation
        DS[Dataset and examples] --> EN[EvaluationSuite engine]
        TR --> EN
        EV[Evaluator suite] --> EN
        EN --> RS[EvaluationReport]
    end
    RS --> RP[JSON and Markdown reports]
    RS --> FA[Failure analysis]
```

Core abstractions:

| Abstraction | Location | Responsibility |
| --- | --- | --- |
| `Agent` / `AgentRun` | `evalith.core.agent` | Invoke an agent; return output + observable execution detail. |
| `Trace`, `Span`, `ToolCall`, `Usage` | `evalith.core.trace` | Canonical execution record. |
| `Example`, `Dataset` | `evalith.core.dataset` | Inputs, expectations, metadata, tags. |
| `EvaluationCase` | `evalith.evaluators.base` | Example + trace pair handed to evaluators. |
| `Evaluator` | `evalith.evaluators.base` | Async scoring interface with declared requirements. |
| `EvaluationResult` | `evalith.core.result` | Score, pass/fail, explanation, evidence, failure. |
| `EvaluationSuite` | `evalith.core.evaluation` | Orchestrates runs, applies evaluators, builds reports. |
| `TraceAdapter` | `evalith.adapters.base` | Converts framework payloads into `AgentRun`. |

The full design, including extension points and data flow, is in
[`docs/architecture.md`](docs/architecture.md).

## Repository structure

```text
evalith/
├── README.md
├── LICENSE
├── .gitignore
├── pyproject.toml
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── SECURITY.md
├── CHANGELOG.md
├── .editorconfig
├── .pre-commit-config.yaml
├── src/
│   └── evalith/
│       ├── __init__.py
│       ├── config.py
│       ├── py.typed
│       ├── core/
│       │   ├── __init__.py
│       │   ├── agent.py
│       │   ├── trace.py
│       │   ├── dataset.py
│       │   ├── evaluation.py
│       │   ├── result.py
│       │   └── exceptions.py
│       ├── evaluators/
│       │   ├── __init__.py
│       │   ├── base.py
│       │   ├── outcome.py
│       │   ├── trajectory.py
│       │   ├── tool_calls.py
│       │   └── performance.py
│       ├── adapters/
│       │   ├── __init__.py
│       │   └── base.py
│       ├── datasets/
│       │   ├── __init__.py
│       │   └── jsonl.py
│       └── reporting/
│           ├── __init__.py
│           ├── json_report.py
│           └── markdown.py
├── tests/
│   ├── conftest.py
│   ├── fixtures/
│   ├── unit/
│   └── integration/
├── examples/
│   ├── README.md
│   └── basic_evaluation.py
├── docs/
│   ├── architecture.md
│   ├── evaluation-methodology.md
│   └── roadmap.md
└── .github/
    ├── ISSUE_TEMPLATE/
    ├── PULL_REQUEST_TEMPLATE.md
    └── workflows/
        └── tests.yml
```

Planned packages that do **not** exist yet: `evalith.benchmarks`,
`evalith.integrations`, `evalith.cli`. They will be added when their first real
implementation lands, not as empty placeholders.

## Installation

Python 3.12 or newer is required.

```bash
pip install evalith
```

> PyPI publication is not set up yet. Until the first release, install from a
> clone:

```bash
git clone https://github.com/Rachit931/evalith.git
cd evalith
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

With [uv](https://docs.astral.sh/uv/):

```bash
uv venv
uv pip install -e ".[dev]"
```

Only `pydantic>=2.7` is required at runtime. Test, lint, and type-check tooling
lives in the `dev` extra.

## Quick start

The snippet below uses the current API and is runnable. A complete version lives
in [`examples/basic_evaluation.py`](examples/basic_evaluation.py).

```python
import asyncio

from evalith import AgentRun, CallableAgent, Dataset, EvaluationSuite, Example, Span, Usage
from evalith.evaluators import ExactMatchEvaluator, StepBudgetEvaluator, ToolSuccessEvaluator


async def lookup_agent(task_input: str) -> AgentRun:
    """A stand-in agent with one tool call and no external dependencies."""
    result = f"results for {task_input}"
    return AgentRun(
        output=f"Answer: {result}",
        spans=[Span.tool("search", arguments={"query": task_input}, result=result)],
        usage=Usage(input_tokens=120, output_tokens=24, cost_usd=0.0004),
    )


dataset = Dataset(
    name="smoke",
    examples=[
        Example(
            id="case-1",
            input="capital of France",
            expected_output="Answer: results for capital of France",
            metadata={"max_steps": 5, "expected_tools": ["search"]},
        )
    ],
)

suite = EvaluationSuite(
    "smoke-suite",
    [ExactMatchEvaluator(), ToolSuccessEvaluator(), StepBudgetEvaluator()],
)

report = asyncio.run(suite.evaluate(dataset, CallableAgent(lookup_agent, name="demo-agent")))

print(report.pass_rate)  # 1.0
for metric in report.metrics:
    print(metric.metric, metric.mean_score, metric.pass_rate)
```

Write the artifacts:

```python
from evalith.reporting import write_json, write_markdown

write_json(report, "evalith-artifacts/smoke.json")
write_markdown(report, "evalith-artifacts/smoke.md")
```

Loading a dataset from JSONL instead of building it in code:

```python
from evalith.datasets import load_jsonl

dataset = load_jsonl("examples/data/smoke.jsonl", name="smoke")
```

Each line is one example:

```json
{"id": "case-1", "input": "capital of France", "expected_output": "Answer: results for capital of France", "metadata": {"max_steps": 5, "expected_tools": ["search"]}}
```

Synchronous callers can use `suite.evaluate_sync(...)`; it raises if invoked
inside a running event loop, where `await suite.evaluate(...)` should be used
instead.

## Execution traces

A trace is the contract between agent execution and evaluation. It is a plain
Pydantic model, so it can be serialised, stored, diffed, and replayed.

```python
from evalith import Span, Trace, Usage

trace = Trace(
    example_id="case-1",
    agent_name="demo-agent",
    agent_version="0.3.1",
    input="capital of France",
    expected_output="Paris",
    output="Paris",
    spans=[
        Span(name="plan", kind="llm", duration_ms=180.0),
        Span.tool("search", arguments={"query": "capital of France"}, result="Paris"),
        Span(name="answer", kind="llm", duration_ms=220.0),
    ],
    usage=Usage(input_tokens=900, output_tokens=80, cost_usd=0.0021),
    metadata={"model": "example-model", "seed": 0},
)

trace.tool_names  # ['search']
trace.failed_tool_calls  # []
trace.step_count  # 3
trace.tool_calls[0].arguments  # {'query': 'capital of France'}
```

Properties worth knowing:

- `trace_id` is generated when the trace is created, so stored traces are
  self-identifying.
- `spans` are stored flat in execution order; hierarchy is expressed with
  `parent_id`. `root_spans` and `children_of(span_id)` reconstruct nested
  sub-agent or multi-step structure.
- `ToolCall` records `name`, `arguments`, `result`, `status`, and `error`.
  `Span.tool(...)` builds a correctly bound tool span.
- `TraceStatus.FAILURE` requires an `error`; a successful trace cannot carry
  one.
- `Usage` fields are optional because runtimes report usage differently.
  `None` means "not reported", never zero.
- `elapsed_ms` uses `duration_ms` when present, otherwise the timestamp
  difference.

## Evaluation workflow

The intended pipeline, end to end:

```text
Agent execution → Trace collection → Dataset → Evaluation engine
    → Metrics → Failure analysis → Report
```

```mermaid
sequenceDiagram
    participant U as User
    participant S as EvaluationSuite
    participant A as Agent
    participant E as Evaluators
    participant R as EvaluationReport

    U->>S: evaluate(dataset, agent)
    loop each example
        S->>A: run(example.input)
        A-->>S: AgentRun(output, spans, usage)
        S->>S: build Trace with input and expectation
        S->>E: applies_to(case)?
        E->>E: evaluate(case)
        E-->>S: EvaluationResult(score, passed, evidence)
    end
    S->>R: aggregate ordered ExampleResults
    R-->>U: metrics, failures, pass rate
```

Concretely:

1. **Define expectations.** Build a `Dataset` (in code or JSONL) where each
   `Example` has an `id`, an `input`, an optional `expected_output`, and
   evaluator metadata such as `max_steps`, `expected_tools`, or a budget.
2. **Wrap the agent.** Implement the `Agent` protocol directly, or wrap a
   function with `CallableAgent`. The agent returns `AgentRun` with its output
   and, ideally, spans, tool calls, and usage.
3. **Choose evaluators.** Compose any subset; a suite requires at least one.
4. **Run the suite.** The engine executes examples (optionally with bounded
   concurrency), records failures instead of aborting, and isolates evaluator
   exceptions as `evaluator_error` results.
5. **Read the report.** `report.pass_rate`, `report.metrics`, and
   `report.failures()` provide aggregate and diagnostic views.
6. **Persist artifacts.** Write JSON for machines and Markdown for humans.

A failing agent execution does not lose the rest of the run: the trace is marked
`FAILURE`, a `reliability.agent_execution` result with reason
`agent_execution_error` is recorded, and evaluation continues (unless the suite
was constructed with `fail_fast=True`, which raises immediately).

## Implemented vs planned

| Capability | Status |
| --- | --- |
| Trace schema (spans, tool calls, usage, errors, hierarchy) | Implemented |
| `Agent` protocol and `CallableAgent` | Implemented |
| Dataset model, validation, JSONL loading | Implemented |
| Evaluation engine with concurrency and failure capture | Implemented |
| Deterministic outcome metrics (`exact_match`, `contains`) | Implemented |
| Deterministic tool-call metrics | Implemented |
| Deterministic trajectory metrics (step budget, loop detection) | Implemented |
| Performance budget metrics (latency, tokens, cost) | Implemented |
| JSON and Markdown reporting | Implemented |
| Adapter protocol and registry | Implemented |
| LLM-as-a-judge evaluators | Planned (Phase 4) |
| Semantic/embedding similarity | Planned |
| Reliability across replicates (variance, flake rate) | Planned |
| Framework adapters (LangGraph, LangChain, Pydantic AI, OpenAI Agents SDK) | Planned (Phase 6) |
| Benchmark suites and regression comparison | Planned (Phase 5) |
| CLI, plugin entry points, observability exporters | Planned (Phase 7) |

No performance numbers, benchmark scores, or framework support claims are made
for unimplemented features.

## Integrations

Evalith is framework-independent by design. The only requirement is that an
adapter (or your code) can produce an `AgentRun` with spans and tool calls.

| Framework | Status |
| --- | --- |
| Custom Python agents | Supported today via the `Agent` protocol / `CallableAgent` |
| LangGraph | Planned — no adapter implemented |
| LangChain | Planned — no adapter implemented |
| Pydantic AI | Planned — no adapter implemented |
| OpenAI Agents SDK | Planned — no adapter implemented |

To register an adapter you write:

```python
from evalith.adapters import register_adapter

register_adapter(MyFrameworkAdapter(), replace=False)
```

The adapter must expose `name: str` and `to_agent_run(payload) -> AgentRun`.
Adapters convert; they do not evaluate.

## Technology stack

- **Python 3.12+**, full type hints, `py.typed` marker.
- **Pydantic v2** for validated, serialisable models (the only runtime
  dependency).
- **Hatchling** as the PEP 517 build backend; standard `pip` and `uv` compatible.
- **pytest** + **pytest-asyncio** for tests, **pytest-cov** for branch coverage.
- **Ruff** for linting and formatting.
- **MyPy** in strict mode for static analysis.
- **pre-commit** for local quality gates.
- **GitHub Actions** for CI on Python 3.12 and 3.13.

No agent framework, LLM SDK, or database is required by the core.

## Development setup

```bash
git clone https://github.com/Rachit931/evalith.git
cd evalith
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pre-commit install
```

Run the checks:

```bash
pytest                                   # test suite
pytest --cov=evalith --cov-report=term-missing
ruff check .                             # lint
ruff format --check .                    # formatting
mypy                                     # static types
pre-commit run --all-files               # everything above
```

CI runs `ruff check .`, `ruff format --check .`, `mypy`, and `pytest` on Python
3.12 and 3.13. The workflow file is
[`.github/workflows/tests.yml`](.github/workflows/tests.yml).

## Configuration

Configuration is optional and mostly driven by explicit arguments. Defaults can
be set with environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `EVALITH_ARTIFACT_DIR` | `evalith-artifacts` | Default directory for reports |
| `EVALITH_LOG_LEVEL` | `INFO` | Logging verbosity |
| `EVALITH_MAX_CONCURRENCY` | `1` | Default in-flight agent executions |
| `EVALITH_RANDOM_SEED` | `0` | Seed recorded in run metadata |
| `EVALITH_JUDGE_MODEL` | unset | Reserved for future judge evaluators |
| `EVALITH_JUDGE_TEMPERATURE` | `0.0` | Reserved for future judge evaluators |

```python
from evalith import EvalithConfig

config = EvalithConfig.from_env()
config.describe()
```

Invalid values raise `ConfigurationError`. Unknown `EVALITH_*` variables are
ignored. No credentials are read, written, or logged by Evalith itself; API keys
for future judge or framework integrations will come from those providers' own
environment variables and must never be committed.

## Roadmap

Phases are sequential in intent; each lists its dependencies. Full detail in
[`docs/roadmap.md`](docs/roadmap.md).

| Phase | Focus | Status |
| --- | --- | --- |
| 1 | Core evaluation abstractions and trace schema | **Complete** (foundation) |
| 2 | Execution capture and dataset management | Partially complete — engine and JSONL loader exist; richer adapters and dataset versioning pending |
| 3 | Deterministic evaluators and tool-call evaluation | Partially complete — first evaluator set shipped; argument/sequence coverage will expand |
| 4 | LLM-based evaluators and judge reliability | Not started |
| 5 | Benchmarking and regression testing | Not started |
| 6 | Framework adapters | Not started |
| 7 | Reporting, observability, and CI integration | Partially complete — JSON/Markdown reports exist; exporters and CI annotations pending |

## Contributing

Contributions are welcome. Read [`CONTRIBUTING.md`](CONTRIBUTING.md) and
[`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) first. Security issues should follow
[`SECURITY.md`](SECURITY.md), not a public issue.

Good first contributions at this stage:

- Additional deterministic evaluators with tests and documented limitations.
- Adapter design feedback for a specific framework.
- Dataset fixtures that expose interesting agent failure modes.
- Documentation corrections, especially where claims outrun the code.

Please do not open a pull request that adds a framework adapter without a
working integration test against that framework.

## License

MIT. See [`LICENSE`](LICENSE). Copyright (c) 2026 Evalith Contributors.

## Acknowledgements

Evalith's design is informed by public work on agent benchmarks and evaluation
tooling, including AgentBench, τ-bench, WebArena, and open evaluation libraries
such as DeepEval and Inspect. Those projects are independent; Evalith is not
affiliated with them and does not vendor their code.

The project also owes a debt to the wider Python open-source ecosystem for
Pydantic, pytest, Ruff, MyPy, Hatchling, and uv, which make a small project like
this practical to maintain.
