# Roadmap

Evalith is developed in phases. Each phase produces something usable on its own;
later phases depend on earlier ones. Status reflects the repository as it stands,
not aspiration.

## Status summary

| Phase | Focus | Status |
| --- | --- | --- |
| 1 | Core evaluation abstractions and trace schema | **Complete** |
| 2 | Execution capture and dataset management | **In progress** |
| 3 | Deterministic evaluators and tool-call evaluation | **In progress** |
| 4 | LLM-based evaluators and judge reliability | Not started |
| 5 | Benchmarking and regression testing | Not started |
| 6 | Framework adapters | Not started |
| 7 | Reporting, observability, and CI integration | Not started |

## Phase 1 — Core evaluation abstractions and trace schema

**Goal:** a stable, framework-independent vocabulary for agent evaluation.

Delivered:

- `Trace`, `Span`, `ToolCall`, `Usage`, `TraceStatus` with validation and
  hierarchy via `parent_id`.
- `Agent` protocol, `AgentRun`, and `CallableAgent`.
- `Example` and `Dataset` with unique-id validation, tags, and metadata.
- `Evaluator` abstraction, `EvaluationCase`, and `EvaluationResult` with
  evidence and failure reasons.
- `EvaluationSuite` engine with bounded concurrency, failure capture, evaluator
  isolation, and ordered reports.
- Exception hierarchy rooted at `EvalithError`.
- Unit tests for models, engine behaviour, and result aggregation.

Exit criteria met: a custom agent can be executed over an in-memory dataset and
produce a structured report without importing any framework.

Known gaps carried forward: replicate execution, streaming traces, model
immutability.

## Phase 2 — Execution capture and dataset management

**Goal:** make it practical to get real agent executions into Evalith and to
manage datasets over time.

Delivered so far:

- JSONL loader with line-numbered errors and comment support.
- Dataset metadata, tags, subset selection, and tag filtering.
- Engine-level timing and usage capture.

Remaining:

- JSONL and JSON dataset writers, plus a dataset manifest with a content hash so
  reports can be tied to an exact dataset version.
- Example families for input-variation experiments (shared task, different
  phrasing).
- A capture helper that records spans from a user-provided callback stream.
- First-party adapters for at least two frameworks (moved to Phase 6 once the
  adapter contract is exercised).
- Dataset validation command (arrives with the CLI in Phase 7).

Dependencies: Phase 1 trace schema. Risk: dataset versioning is easy to
half-implement; the content hash must cover normalised content, or reports will
claim comparability they do not have.

## Phase 3 — Deterministic evaluators and tool-call evaluation

**Goal:** broad, cheap, CI-safe metrics before any judge work.

Delivered so far:

- Outcome: `exact_match`, `contains`.
- Tool calls: ordered/unordered `tool_sequence`, `tool_arguments` subset
  matching, `tool_success`.
- Trajectory: `step_budget`, `no_tool_loops`.
- Performance: latency, token, and cost budgets with graded scores.

Remaining:

- JSON and schema validation metrics for structured outputs.
- Argument normalisation hooks (dates, enums, numeric tolerance) so evaluators
  do not need per-dataset forks.
- Trajectory metrics that need a reference trace: edit distance over tool
  sequences, required-before-forbidden ordering constraints, unnecessary-action
  counts.
- Multi-metric composition helpers (for example an "all of" evaluator), with
  explicit aggregation semantics.
- Property-based tests for normalisation and loop detection.

Dependencies: Phase 2 capture (metrics are only as good as the spans) and
Phase 1 result schema. Risk: adding many narrow evaluators without shared
configuration conventions will fragment the API; conventions must be documented
in `docs/evaluation-methodology.md` with every addition.

## Phase 4 — LLM-based evaluators and judge reliability

**Goal:** evaluate semantic quality without pretending it is deterministic.

Planned:

- Judge client abstraction with provider-agnostic configuration; no provider SDK
  in core dependencies.
- Rubric-based outcome judging (correctness, completeness, instruction
  following) with reference-guided and reference-free variants.
- Pairwise comparison with order randomisation.
- Evidence capture: rubric version, judge model, temperature, seed, raw output,
  parsed verdict.
- Judge reliability tooling: repeated sampling, agreement rates, calibration
  against a small human-labelled set, and documented bias probes (position,
  verbosity, self-preference).
- Caching of judge calls keyed by prompt hash, model, and parameters, so reruns
  are reproducible and cheap.

Dependencies: Phase 3 conventions for metric naming and evidence; optional
provider extras; a human-labelled calibration set. Risk: judges are the most
likely source of false confidence. Nothing in this phase may become a default CI
gate without calibration data.

## Phase 5 — Benchmarking and regression testing

**Goal:** compare agent versions and models, and detect regressions.

Planned:

- Benchmark definition: dataset + suite + budgets + metadata, versioned and
  shareable.
- Replicate execution (`n` runs per example) with per-example grouping.
- Reliability metrics: pass@k, pass^k, flake rate, retry behaviour, variance.
- Report comparison: per-metric deltas, per-example transitions
  (pass→fail, fail→pass), and significance-aware thresholds for noisy metrics.
- Baseline storage and a regression gate suitable for CI.
- Experiment metadata: agent version, model, prompt version, dataset hash, seed,
  environment.

Dependencies: Phase 4 for semantic metrics (optional), Phase 2 dataset hashing,
Phase 3 stable metric names. Risk: significance testing on small datasets can
create false reassurance; the comparison tooling must display `n` and uncertainty
prominently.

## Phase 6 — Framework adapters

**Goal:** plug in real agent frameworks without touching core.

Planned, in likely order:

1. LangGraph — callback/event stream to spans.
2. LangChain — callback handler to spans and tool calls.
3. Pydantic AI — run result and message history to spans.
4. OpenAI Agents SDK — trace/span export to spans.
5. Custom runtime guide and reference adapter.

Each adapter ships as an optional extra with a pinned minimum version, an
integration test against a fake model or recorded payload, and documentation of
what it cannot capture.

Dependencies: Phase 2 capture conventions and the adapter registry. Risk: each
framework's tracing model changes; adapters need version ranges and skip markers
rather than tight pins in core.

## Phase 7 — Reporting, observability, and CI integration

**Goal:** make reports useful to teams and pipelines, not only notebooks.

Delivered so far:

- JSON artifacts including metric summaries.
- Markdown reports with metrics table and failure list.

Remaining:

- CLI: `evalith run`, `evalith validate`, `evalith compare`, `evalith report`.
- Plugin entry points for evaluators, adapters, and reporters.
- Report comparison CLI and GitHub Actions annotation output.
- HTML report with per-example drill-down.
- Optional exporters (OpenTelemetry, provider observability platforms) behind
  extras.
- JUnit XML output for CI test reporters.

Dependencies: Phase 5 comparison semantics; Phase 1 result schema. Risk: the CLI
can become a second public API. Commands should be thin wrappers over the Python
API, with no logic that exists only in the CLI.

## Sequencing rationale

```mermaid
flowchart LR
    P1[Phase 1<br/>Core schema] --> P2[Phase 2<br/>Capture and datasets]
    P2 --> P3[Phase 3<br/>Deterministic metrics]
    P3 --> P4[Phase 4<br/>LLM judges]
    P3 --> P5[Phase 5<br/>Benchmarks and regression]
    P4 --> P5
    P2 --> P6[Phase 6<br/>Framework adapters]
    P5 --> P7[Phase 7<br/>Reporting and CI]
```

- The trace schema gates everything; changing it later invalidates stored
  reports.
- Deterministic metrics come before judges because they are cheap, stable, and
  expose whether capture is correct.
- Reliability needs replicates, which belong with benchmarking, not with the
  first engine.
- Adapters can start once capture conventions are stable, in parallel with judge
  work.
- Reporting polish is last because the shape of comparisons must be settled
  first.

## Versioning policy

- Pre-1.0: minor versions may include breaking changes. Every breaking change is
  recorded in `CHANGELOG.md` with a migration note.
- Stored artifacts (traces and reports) include explicit model fields but no
  schema version yet. A `schema_version` field will be added before Phase 5;
  until then, do not rely on long-term artifact compatibility.
- Deprecations are announced one minor release before removal where practical.

## Out of scope

- Hosting models, managing provider credentials, or proxying API calls.
- Executing untrusted agent code in a sandbox; Evalith runs agents in-process.
- A general-purpose observability backend or trace database.
- Leaderboards or hosted benchmark services. Dataset and harness sharing may be
  documented, but Evalith will not rank vendors.

## Definition of done for a feature

A feature is complete when it has: typed implementation, unit tests including
failure and inapplicable paths, documentation of its scoring semantics and
limitations, an entry in `CHANGELOG.md`, and passing lint, type checks, and CI.
Evaluators additionally require evidence in every result.
