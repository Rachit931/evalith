# Architecture

This document describes Evalith's architecture as implemented, plus the seams
intended for planned work. It separates what exists from what is proposed so the
documentation cannot be mistaken for a specification of finished features.

## Goals

1. **Evaluate process as well as outcome.** Traces must carry enough structure to
   judge tool choice, arguments, ordering, retries, and cost — not just a final
   string.
2. **Remain framework-independent.** No agent framework, LLM SDK, or tracing
   backend is a core dependency.
3. **Make results auditable.** Every score carries an explanation, evidence, and
   a machine-readable failure reason when it fails.
4. **Keep the core small.** Abstractions are added only when a real evaluator,
   adapter, or reporter needs them.
5. **Be reproducible.** Datasets are versionable data, reports are serialisable,
   and a run's configuration is recorded in report metadata.

## Non-goals

- Evalith is not an agent runtime, orchestration framework, or tool executor.
- Evalith does not host models or manage API keys for providers.
- Evalith does not replace observability platforms; it consumes execution data
  they can also store.
- The core does not enforce a specific dataset format beyond the model schema.

## Layering

```mermaid
flowchart TD
    subgraph Entry points
        PY[Python API]
        CLI[CLI - planned]
    end
    subgraph Orchestration
        EN[EvaluationSuite]
    end
    subgraph Domain model
        TR[Trace, Span, ToolCall, Usage]
        DS[Dataset, Example]
        RS[EvaluationResult, EvaluationReport]
    end
    subgraph Extension points
        EV[Evaluator implementations]
        AD[Trace adapters]
        RP[Reporters]
    end
    subgraph Infrastructure
        CFG[EvalithConfig]
        EX[Exceptions]
    end
    PY --> EN
    CLI -.-> EN
    EN --> TR
    EN --> DS
    EN --> EV
    EN --> RS
    EV --> TR
    AD --> TR
    RS --> RP
    CFG --> EN
    EX --> EN
```

Dependency rule: **domain models depend on nothing but Pydantic and the exception
module.** The engine depends on models and the evaluator interface. Concrete
evaluators depend on models. Adapters and reporters depend on models. Nothing in
`core` imports a concrete evaluator, adapter, framework, or reporter, with the
single deliberate exception that the engine imports the abstract
`Evaluator`/`EvaluationCase` types it must call.

## Core abstractions

### Agent and AgentRun

`evalith.core.agent` defines a structural protocol, not a base class:

```python
class Agent(Protocol):
    name: str

    async def run(self, task_input: Any) -> AgentRun: ...
```

Why a protocol:

- Existing agents do not need inheritance or Evalith imports in their runtime.
- Duck typing keeps unit tests trivial.
- Adapters can return the same `AgentRun` regardless of framework.

`AgentRun` is the *only* thing an agent must produce. It holds `output`,
`spans`, `usage`, and `metadata`. An agent that cannot report spans still works;
metrics that require spans simply do not apply.

`CallableAgent` adapts plain functions. Async callables are awaited directly;
sync callables run via `asyncio.to_thread` so a blocking agent does not stall the
engine's event loop. Exceptions are wrapped in `AgentExecutionError`.

### Trace and Span

`evalith.core.trace` is the heart of the model:

| Model | Purpose | Key invariants |
| --- | --- | --- |
| `Trace` | One execution from input to output | `status=failure` requires `error`; success cannot carry one |
| `Span` | One unit of work | `kind=tool` requires a bound `ToolCall`; `tool_call` is invalid on other kinds |
| `ToolCall` | Tool invocation | `name` non-empty; `failed` derived from status or error |
| `Usage` | Tokens and cost | Optional fields mean "not reported"; negative values rejected |

Decisions worth noting:

- **Spans are a flat, ordered list with `parent_id`.** Flat storage keeps
  serialisation simple, preserves execution order, and makes filtering cheap.
  Hierarchy is reconstructed with `root_spans` and `children_of()`. A recursive
  child list would complicate partial traces and duplication.
- **Tool data lives on the span that performed it.** There is no second
  `Trace.tool_calls` field to drift out of sync; `trace.tool_calls` is derived.
- **Timestamps are timezone-aware UTC.** Durations are milliseconds as floats,
  because sub-millisecond tool calls are common.
- **`extra="forbid"` on every model.** Typos in trace construction fail loudly
  instead of silently dropping data that an evaluator later misses.

Hierarchical and multi-agent traces are supported structurally: sub-agent spans
set `parent_id` to their orchestrator span, and `kind` distinguishes agent, LLM,
tool, and retrieval work. No multi-agent semantics are encoded beyond nesting.

### Dataset and Example

`Dataset` is an ordered collection with unique example ids, validated on
construction. `Example` carries:

- `id` — stable identifier used in reports and failures.
- `input` — passed verbatim to the agent.
- `expected_output` — optional reference, only meaningful to evaluators that
  need it.
- `metadata` — evaluator expectations (`expected_tools`,
  `expected_tool_arguments`, `max_steps`, budgets) and any run-specific context.
- `tags` — for filtering and slicing.

Dataset loading is a separate module (`evalith.datasets.jsonl`) so the domain
model does not depend on I/O. `Dataset.from_jsonl` performs a local import to
avoid a package cycle.

### Results

```mermaid
classDiagram
    class EvaluationResult {
        evaluator: str
        metric: str
        category: EvaluationCategory
        score: float?
        passed: bool?
        explanation: str?
        evidence: Evidence[]
        failure: FailureInfo?
        metadata: dict
    }
    class ExampleResult {
        example_id: str
        trace: Trace
        results: EvaluationResult[]
        passed: bool?
    }
    class EvaluationReport {
        suite: str
        examples: ExampleResult[]
        metrics: MetricSummary[]
        pass_rate: float?
    }
    EvaluationReport --> ExampleResult
    ExampleResult --> EvaluationResult
```

`EvaluationResult` is intentionally not a generic "score record":

- `passed` is separate from `score` because a graded score and a threshold are
  different facts. A metric can report a score without gating a run.
- `failure.reason` is a stable code, not prose, so downstream tooling and
  analysis can group failures without parsing messages.
- `evidence` holds truncated previews and structured data. Truncation is
  deliberate: reports must stay readable.
- A passing result may not carry failure information (enforced by validation).

`ExampleResult.passed` aggregates conservatively: `False` if any metric failed,
`True` only if all gated metrics passed, `None` when nothing gated the example.
This keeps evaluator crashes (`passed=None`) from silently counting as agent
failures.

`MetricSummary` aggregates by metric name across examples: evaluation count,
scored count, mean score, pass/fail counts, and pass rate
(`passed / (passed + failed)`, or `None` when nothing was gated).

### Evaluation engine

`EvaluationSuite` is the only component that knows about datasets, agents, and
evaluators at once. Its contract:

1. Validate suite name and non-empty evaluator list at construction.
2. Execute the agent once per example, bounded by `asyncio.Semaphore(concurrency)`.
3. Timestamp each execution and build a `Trace` containing the example input and
   expectation.
4. On agent exception: record a failed trace and an
   `engine.agent_execution` result with reason `agent_execution_error`; continue
   unless `fail_fast=True`.
5. For each evaluator: skip when `applies_to()` is false; catch exceptions and
   record `evaluator_error` with `passed=None`; skip `None` returns.
6. Aggregate results in dataset order regardless of completion order.
7. Record dataset name, agent name, evaluator names, and concurrency in report
   metadata.

Concurrency was included early because evaluating agents is I/O-bound; the
implementation preserves deterministic output ordering, which matters for
diffing reports.

`evaluate_sync` wraps `asyncio.run` for scripts. It refuses to run inside an
existing event loop instead of failing obscurely.

## Evaluator architecture

```python
class Evaluator(ABC):
    name: ClassVar[str]
    metric: ClassVar[str]
    category: ClassVar[EvaluationCategory]
    requires: ClassVar[frozenset[str]] = frozenset()

    def applies_to(self, case: EvaluationCase) -> bool: ...
    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None: ...
```

Design choices:

- **Async by default.** Deterministic evaluators gain nothing from async, but
  changing the signature later would break every implementation once judge-based
  metrics arrive. The cost is one unused `await`.
- **`None` means not applicable.** Missing reference data or unreported usage is
  not a failure. Evaluators that cannot judge must say so, and the engine drops
  them.
- **Declarative `requires`.** It documents which trace fields matter and is
  intended for future static coverage checks. It is not enforced by the engine;
  `applies_to` is the runtime gate.
- **Subclass identity validation.** A concrete evaluator must define non-empty
  `name`, `metric`, and `category`; `__init_subclass__` rejects omissions at
  import time.
- **Construction-time validation.** Invalid budgets fail immediately with
  `ConfigurationError`, not mid-run.
- **Result construction through `Evaluator.result()`.** This guarantees the
  evaluator identity fields are consistent and reduces boilerplate.

Shipped evaluators, grouped by module:

| Module | Evaluator | Notes |
| --- | --- | --- |
| `outcome` | `ExactMatchEvaluator`, `ContainsExpectedEvaluator` | Case/whitespace normalisation configurable |
| `tool_calls` | `ToolSequenceEvaluator`, `ToolArgumentsEvaluator`, `ToolSuccessEvaluator` | Expectations from constructor or example metadata |
| `trajectory` | `StepBudgetEvaluator`, `LoopDetectionEvaluator` | Structural checks only |
| `performance` | `LatencyBudgetEvaluator`, `TokenBudgetEvaluator`, `CostBudgetEvaluator` | Inactive without a budget |

Reliability evaluators are **not implemented**. They require repeated execution
per example, which the engine does not yet perform; adding a replicate dimension
is a Phase 5 change, not a cosmetic one.

## Adapter architecture

Adapters convert framework-specific execution records into `AgentRun`:

```mermaid
flowchart LR
    LG[LangGraph state and callbacks - planned] --> ALG[LangGraph adapter]
    LC[LangChain callbacks - planned] --> ALC[LangChain adapter]
    PA[Pydantic AI run - planned] --> APA[Pydantic AI adapter]
    CU[Custom runtime] --> ACU[Your adapter]
    ALG --> AR[AgentRun]
    ALC --> AR
    APA --> AR
    ACU --> AR
    AR --> TR[Trace built by the engine]
```

`TraceAdapter` is a runtime-checkable protocol with `name` and
`to_agent_run(payload)`. The registry (`register_adapter`, `get_adapter`,
`available_adapters`, `unregister_adapter`) lets applications plug adapters in
without patching Evalith. No concrete framework adapter ships yet; the seam
exists so the first one has somewhere to land.

Adapters are responsible for:

- Mapping framework steps to spans, preserving order and nesting.
- Translating tool invocations into `ToolCall` objects.
- Extracting token usage and cost when available.
- Raising `AdapterError` with actionable messages when payloads are unsupported.

Adapters are **not** responsible for scoring. Keeping conversion and evaluation
apart means a new framework only needs a converter, not a parallel metrics
implementation.

## Data flow

```mermaid
sequenceDiagram
    participant C as Caller
    participant S as EvaluationSuite
    participant A as Agent
    participant E as Evaluator
    participant R as Report

    C->>S: evaluate(dataset, agent, concurrency=N)
    par for each example
        S->>A: run(input)
        alt agent raised
            A-->>S: exception
            S->>S: failed Trace + agent_execution result
        else agent returned AgentRun
            A-->>S: AgentRun
            S->>S: Trace with input, expectation, timing
            loop each evaluator
                S->>E: applies_to(case)?
                E-->>S: bool
                S->>E: evaluate(case)
                E-->>S: EvaluationResult or None
            end
        end
    end
    S->>R: ordered ExampleResults + metadata
    R-->>C: metrics, failures, pass rate
```

Serialisation flow: `EvaluationReport` → `report_to_dict` → JSON artifact, or
`to_markdown` for human review. Markdown and JSON are generated from the same
model, so they cannot disagree.

## Extensibility strategy

**Adding an evaluator.** Subclass `Evaluator`, define `name`, `metric`,
`category`, `requires`, implement `applies_to` and `evaluate`, build results
with `self.result(...)`. Include evidence for any non-obvious score. Add unit
tests covering pass, fail, and not-applicable paths.

**Adding an adapter.** Implement `TraceAdapter`, register it, and add an
integration test against the real framework version you support. Pin the
framework in an optional extra, never in core dependencies.

**Adding a reporter.** Consume `EvaluationReport`; do not re-implement scoring.
Reporters belong in `evalith.reporting` unless they carry heavy dependencies, in
which case they belong behind an optional extra.

**Adding a dataset format.** Loaders return `Dataset`; they live in
`evalith.datasets`. Validation errors must name the file and location.

## Design trade-offs and known limitations

- **No plugin entry points yet.** Registry-driven extension exists for adapters
  only. Evaluators are passed explicitly to a suite; there is no discovery
  mechanism. This is deliberate until the API stabilises.
- **No replicate execution.** Reliability metrics need multiple runs per example
  with grouping. Current `ExampleResult` assumes one trace per example.
- **Span count is a proxy for steps.** Agents that do not emit spans score zero
  steps, and step budgets are meaningless without instrumentation.
- **No streaming or partial traces.** Traces are assembled after execution
  finishes. Long-running agents cannot be evaluated incrementally.
- **Single-process execution.** No distributed workers, persistence, or resume.
- **Cost depends on the agent.** `Usage.cost_usd` is whatever the runtime
  reports; Evalith does not maintain a price table.
- **Pydantic models are mutable by default.** Trace and result models can be
  modified after construction. Immutability was not imposed because adapters
  often build traces incrementally; this may change.
- **Evaluation results are not signed or verified.** Treat reports as untrusted
  input when consuming them from elsewhere.

## Module dependency rules

```text
exceptions  <- (everything)
trace       <- agent, dataset-independent, result, evaluators
dataset     <- result-independent, evaluators, engine, datasets
result      <- reporting, engine
agent       <- engine
evaluators.base <- concrete evaluators, engine
engine      -> core.*, evaluators.base
adapters    -> core.agent
datasets    -> core.dataset
reporting   -> core.result
```

Forbidden: any concrete evaluator importing the engine; any core module
importing `evalith.reporting` or a framework package; any module importing an
optional integration at import time.
