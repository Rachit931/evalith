# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Initial project scaffold: `src` layout, Hatchling build backend, Ruff, MyPy,
  and pytest configuration.
- Core data model: `Trace`, `Span`, `ToolCall`, `Usage`, and `TraceStatus`.
- `Agent` protocol, `AgentRun` model, and `CallableAgent` wrapper for
  framework-independent execution capture.
- `Example` / `Dataset` models plus a JSONL dataset loader.
- Evaluation engine (`EvaluationSuite`) with sequential and bounded-concurrency
  execution, failure capture, and structured reports.
- Deterministic evaluators for outcomes (exact match, contains), tool calls
  (ordered sequence, execution success), trajectory (step budget, loop
  detection), and performance (latency, tokens, cost budgets).
- Adapter protocol and adapter registry for future framework integrations.
- Reporting helpers for JSON and Markdown output.
- Documentation: architecture, evaluation methodology, and roadmap.

### Removed

- GitHub Actions workflow, issue-form YAML, and the pre-commit configuration.
  Quality checks are run manually with pytest, Ruff, and MyPy.

[Unreleased]: https://github.com/Rachit931/evalith/commits/main
