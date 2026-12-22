# Examples

Runnable examples live here. They use only the package and the standard library;
no API keys or network access are required.

## Basic evaluation

```bash
pip install -e ".[dev]"
python examples/basic_evaluation.py
```

The script loads `data/smoke.jsonl`, wraps a deterministic stand-in agent in
`CallableAgent`, runs a suite of deterministic evaluators, prints a Markdown
report, and writes JSON and Markdown artifacts to `evalith-artifacts/`.

The dataset's third case is deliberately unsatisfiable by the demo agent so the
output includes a diagnosed failure (`output_mismatch`). That is intended: a
report that only ever shows passes is not a useful example.

## What the example demonstrates

- Building traces from ordinary function output without a framework.
- Supplying evaluator expectations through example metadata.
- Mixing metrics that need a reference output with structural metrics that do
  not.
- Producing machine-readable and human-readable reports from the same run.

Examples are illustrative, not benchmarks. They use a fake tool and are not
evidence of any model or agent's performance.
