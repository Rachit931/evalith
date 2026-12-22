# Evaluation methodology

This document defines how Evalith measures agents: what each metric computes,
when it refuses to score, how results aggregate, and where the measurements can
mislead. It describes the deterministic metrics that exist today and sketches the
planned judge-based and reliability work without claiming they are implemented.

## Principles

1. **Evidence before scores.** A result without an explanation or evidence is a
   bug, not a metric.
2. **Applicability is explicit.** Missing reference output, missing usage, or an
   absent budget means "not evaluated", never "passed".
3. **Deterministic metrics are preferred when they answer the question.** A
   string comparison is cheaper, faster, and more reproducible than a judge.
4. **Process and outcome are measured separately.** One aggregate "quality"
   number hides which of the two failed.
5. **Comparability requires context.** Scores are comparable only when the
   dataset, evaluator configuration, agent version, model, and sampling settings
   match.

## Normalisation used by text metrics

`ExactMatchEvaluator` and `ContainsExpectedEvaluator` render values as text
before comparison:

1. Strings are used as-is; other values are serialised with
   `json.dumps(value, sort_keys=True, default=str)`, falling back to `str()` if
   that fails.
2. Whitespace is collapsed to single spaces (exact match can disable this and
   only strip). Leading and trailing whitespace is always removed.
3. Comparison is case-insensitive by default (`str.casefold`), configurable with
   `case_sensitive=True`.

Consequences: `"Paris"`, `" paris "`, and `"PARIS"` are equal by default.
`"Paris, France"` is not equal to `"Paris"` under exact match. Punctuation and
unicode normalisation are **not** applied; NFKC normalisation is not performed.
These choices are documented rather than hidden because they change scores.

## Outcome evaluation

### `exact_match`

- **Question:** did the agent produce the reference answer?
- **Applies when:** both final output and expected output are non-`None`.
- **Score:** `1.0` on a normalised match, `0.0` otherwise.
- **Pass:** equal to the match.
- **Failure reason:** `output_mismatch`.
- **Evidence:** previews of actual and expected output; normalisation flags.

Limitations: brittle for free-form answers, sensitive to formatting, unable to
recognise semantic equivalence, and only as good as the reference. Multiple valid
answers require multiple examples or a different metric.

### `contains`

- **Question:** does the output contain the required content?
- **Applies when:** output and expected output are non-`None`.
- **Score:** `1.0` when the normalised expected string is a substring of the
  normalised output, else `0.0`.
- **Pass:** equal to the match.
- **Failure reasons:** `content_missing`, or `empty_expectation` when the
  reference is empty (an empty expectation cannot be judged and is failed rather
  than silently passed).
- **Evidence:** previews of output and required content.

Limitations: rewards verbose answers, can pass on accidental mention, and does not
check that the contained text is used correctly.

## Trajectory evaluation

Trajectory metrics score the path, not the answer. They are structural and
deterministic.

### `step_budget`

- **Question:** did the agent stay within an allowed number of steps?
- **Budget source:** constructor `max_steps`, else example metadata
  `max_steps`. With neither, the evaluator does not apply.
- **Observed value:** `trace.step_count`, the number of spans.
- **Score:** `1.0` within budget, otherwise `budget / steps` (graded, so large
  overruns rank worse than small ones).
- **Pass:** `steps <= budget`.
- **Failure reason:** `step_budget_exceeded`, with `steps`, `budget`, and
  `over_by` in details.

Limitations: a span is not necessarily a semantic decision. Agents with coarse
instrumentation look efficient; agents that log every token look wasteful. A
budget is a policy choice, not a universal quality threshold. Zero-span agents
pass any budget, which may hide missing instrumentation.

### `no_tool_loops`

- **Question:** is the agent stuck repeating an identical tool call?
- **Signature:** tool name plus canonical JSON of its arguments
  (`sort_keys=True`, `default=str`).
- **Algorithm:** scan tool calls in execution order and find the longest run of
  consecutive identical signatures.
- **Threshold:** constructor `max_repeats` (default `3`), overridable per example
  with metadata `max_tool_repeats`; minimum `2`.
- **Score:** `1.0` when the longest run is within threshold, else `0.0`.
- **Pass:** `longest_run <= threshold`.
- **Failure reason:** `repeated_tool_calls`, with the signature, repeat count,
  and threshold.

Limitations: only detects *consecutive* repetition. Alternating loops
(`search → fetch → search → fetch`) are not caught. Legitimate retries with
identical arguments (for example polling a job status) can be flagged, so the
threshold must reflect the task. It does not inspect whether repeated results
were actually identical.

**Not implemented:** plan adherence, unnecessary-action detection, decision
quality, or step efficiency relative to a reference trajectory. These require
either reference traces or a judge and are listed in the roadmap.

## Tool-call evaluation

### `tool_sequence`

- **Question:** did the agent call the expected tools?
- **Expectation source:** constructor `expected` or example metadata
  `expected_tools` (string or list of strings).
- **Ordered mode (default):** each expected name must appear in order; this is a
  subsequence match, so extra calls between expected ones are allowed and
  reported as evidence.
- **Unordered mode:** the multiset of observed names must cover the expected
  multiset.
- **Score:** `matched / len(expected)`.
- **Pass:** every expected tool was found.
- **Failure reason:** `tool_sequence_mismatch`, with expected, observed, and
  missing lists.
- **Not applicable:** no expectation, or an empty expectation (rejected at
  construction or on metadata validation).

Limitations: requires a specified order even when several orders are valid.
Extra calls are recorded but do not fail the metric, so redundant tool use is not
penalised here. It does not verify that a call's result was used.

### `tool_arguments`

- **Question:** did calls to expected tools carry the required argument values?
- **Expectation source:** constructor mapping or example metadata
  `expected_tool_arguments`, shaped as `{tool_name: {arg: required_value}}`.
- **Semantics:** subset match — every required key must be present with an equal
  value; additional arguments are allowed. Only calls to tools named in the
  expectation are checked; calls for other tools are ignored, and missing expected
  calls are left to `tool_sequence`.
- **Applies when:** at least one expected tool was actually called.
- **Score:** `(checked - mismatched) / checked`.
- **Pass:** no mismatched calls.
- **Failure reason:** `tool_argument_mismatch`, with per-call mismatch details.
- **Errors:** malformed metadata raises `EvaluatorError`, which the engine records
  as `evaluator_error`.

Limitations: equality is exact Python equality. `"2026-01-01"` does not equal a
`date` object, and `1` equals `True` in Python. Normalising argument types is the
adapter's or dataset author's responsibility. Partial credit counts calls, not
importance: one wrong optional argument costs the same as one wrong required
argument.

### `tool_success`

- **Question:** did tool execution complete without errors?
- **Applies when:** at least one tool call exists.
- **Score:** `(total - failed) / total` where a call is failed if its status is
  `error` or it carries an error message.
- **Pass:** no failed calls.
- **Failure reason:** `tool_call_failed`, with failed tool names and error
  strings.

Limitations: a tool can return HTTP 200 with an error payload; without an
instrumented error status, Evalith cannot know. Mocked tools that never fail make
this metric vacuous.

## Reliability evaluation

**Status: planned, not implemented.**

Reliability is about behaviour across repeated execution, which the current
engine does not perform. The intended definitions, to be implemented with a
replicate dimension in `ExampleResult`:

- **Consistency / flake rate:** fraction of examples whose pass/fail decision
  changes across `n` identical runs.
- **`pass@k` and `pass^k`:** probability at least one / all of `k` runs succeed.
  These answer different deployment questions and must not be conflated.
- **Failure rate:** proportion of runs that raise or end in a failed trace.
- **Retry behaviour:** number of retries per example, recovery after a failed
  tool call, and whether retries change arguments.
- **Robustness to input variation:** score stability across paraphrases or
  perturbations of the same task, grouped by a shared example family id.

Until this exists, do not read a single-run report as evidence of reliability.
One pass is one sample.

## Performance evaluation

### `latency_ms`

- **Observed value:** wall-clock duration around `agent.run(...)`, in
  milliseconds, recorded by the engine.
- **Budget source:** constructor `budget_ms` or metadata `max_duration_ms`.
- **Score:** `1.0` within budget, otherwise `budget / observed`.
- **Pass:** `observed <= budget`.
- **Failure reason:** `latency_budget_exceeded`.

### `total_tokens`

- **Observed value:** `usage.input_tokens + usage.output_tokens`; a single
  reported side counts on its own.
- **Budget source:** constructor `budget_tokens` or metadata `max_total_tokens`.
- **Score / pass:** as above; failure reason `token_budget_exceeded`.

### `cost_usd`

- **Observed value:** `usage.cost_usd` as reported by the agent runtime.
- **Budget source:** constructor `budget_usd` or metadata `max_cost_usd`.
- **Score / pass:** as above; failure reason `cost_budget_exceeded`.

All three do not apply when the budget is absent or the corresponding value was
not reported.

Measurement caveats:

- Latency includes queueing inside the engine's semaphore? No — the timer starts
  inside the per-example task after the semaphore is acquired, so it measures
  agent execution, not waiting for a slot. It does include provider retries
  performed inside the agent.
- Cold starts, network variance, provider load, and local CPU contention make
  single measurements noisy. Compare distributions, not one run.
- Token accounting differs by provider and framework. Cache hits, reasoning
  tokens, and image tokens may be counted differently. Record the model and
  provider in `metadata`.
- Cost is only as accurate as the runtime's reporting. Evalith does not maintain
  a price table, so cost is not recomputed from tokens.

## Deterministic versus LLM-as-a-judge evaluation

| Aspect | Deterministic | LLM-as-a-judge (planned) |
| --- | --- | --- |
| Reproducibility | High, given fixed inputs | Limited: model, version, temperature, seed matter |
| Cost | Negligible | Per-evaluation tokens and latency |
| Coverage | Narrow, well-defined properties | Open-ended quality, semantics, rubrics |
| Failure modes | Brittle normalisation, proxy mismatch | Bias, drift, prompt sensitivity, self-preference |
| Auditability | Direct: the rule is the explanation | Requires rubric, prompt, and judge output in evidence |
| Suitable for CI gates | Yes, when thresholds are stable | Only with calibration and variance control |

Planned judge methodology (Phase 4), to be validated before it gates anything:

- **Rubrics over single prompts**, with explicit criteria and scoring anchors.
- **Reference-guided judging** where a gold answer exists, to reduce drift.
- **Multiple samples per judgement** and agreement reporting, not a single call.
- **Calibration against human labels** on a held-out subset; report agreement,
  not just correlation.
- **Bias controls:** randomise candidate order for pairwise judgements, strip
  identifying model names where possible, and cap answer length effects.
- **Prompt-injection resistance:** judge inputs are untrusted; the judge prompt
  must delimit candidate text and ignore instructions inside it.
- **Full evidence capture:** rubric version, judge model, temperature, seed,
  raw judge output, and parsed score.

Known judge biases to measure rather than assume away: position bias,
verbosity bias, self-preference for the judging model's own outputs, sycophancy
toward confident answers, and sensitivity to formatting. Models trained on public
benchmarks may also have seen them, which inflates scores.

## Aggregation and reporting semantics

- `MetricSummary.mean_score` is the unweighted mean over results that reported a
  numeric score. Results with `score=None` are excluded and counted only in
  `evaluations`.
- `MetricSummary.pass_rate` is `passed / (passed + failed)`. Results with
  `passed=None` (ungated metrics or evaluator errors) are excluded from the
  denominator.
- `ExampleResult.passed` is `False` if any metric failed, `True` only if all
  gated metrics passed, `None` if nothing was gated.
- `EvaluationReport.pass_rate` applies the same rule at example level.
- There is **no weighting** between metrics and no overall "agent score".
  Weighting encodes product priorities, which belong in the consuming system, not
  in a general framework.
- No confidence intervals are computed. With small datasets, differences of a few
  percentage points are noise.

## Sources of measurement bias and limitations

1. **Dataset bias.** Examples reflect their authors' tasks, tools, and language.
   Performance on them is not performance on your users.
2. **Contamination and leakage.** Public benchmarks may be in model training data.
   Private, held-out datasets are stronger evidence.
3. **Small samples.** Five examples produce unstable pass rates. Report `n`.
4. **Single-run evaluation.** Agent sampling is stochastic; without replicates,
   variance is invisible.
5. **Proxy metrics.** Step count is not efficiency; substring containment is not
   correctness; tool-name order is not good planning.
6. **Mocked tools.** Deterministic mocks make tests reproducible but can conceal
   real API failure modes.
7. **Timing and cost noise.** Shared infrastructure and provider variance affect
   both.
8. **Normalisation choices.** Case folding and whitespace collapsing change
   outcomes; they are documented but remain policy.
9. **Evaluator bugs.** Exceptions are isolated as `evaluator_error` with
   `passed=None` and excluded from pass rates, which prevents false failures but
   also means a broken evaluator can be overlooked. Monitor for
   `evaluator_error` results.
10. **Missing instrumentation.** Agents that do not emit spans or usage are
    scored only on what they report; absence is not evidence of efficiency.
11. **Reference quality.** Exact match and containment are upper-bounded by the
    correctness and completeness of the expected output.
12. **Aggregation without uncertainty.** Means of means and unweighted pass rates
    can hide per-tag regressions; slice by tag before drawing conclusions.

Mitigations available today: version datasets, record agent/model/seed metadata
in reports, slice by tags, inspect failures rather than only pass rates, and
prefer metrics that directly encode the property you care about.
