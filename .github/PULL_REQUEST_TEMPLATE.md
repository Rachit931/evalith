## Summary

<!-- What changes, and why? Link the issue this closes. -->

Closes #

## Type of change

- [ ] Bug fix (non-breaking)
- [ ] New feature (non-breaking)
- [ ] Breaking change (documented in CHANGELOG.md)
- [ ] Documentation only
- [ ] Refactor or tooling

## How it was verified

<!-- Commands run, and any manual checks. Do not claim CI passing before it runs. -->

```bash
pytest
ruff check .
ruff format --check .
mypy
```

## Checklist

- [ ] Tests cover the change, including failure and not-applicable paths.
- [ ] Public behaviour and scoring semantics are documented.
- [ ] `CHANGELOG.md` has an entry under "Unreleased" for user-visible changes.
- [ ] No framework, LLM SDK, or other heavyweight dependency was added to core.
- [ ] No credentials, `.env` files, private datasets, traces, or generated
      reports are included.
- [ ] README or docs are updated where claims would otherwise be inaccurate.
- [ ] Any new evaluator states its requirements and returns evidence.
