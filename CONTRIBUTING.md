# Contributing to Evalith

Thanks for your interest. Evalith is an early-stage project, and the most
valuable contributions right now are design discussion, bug reports, and small,
well-tested changes that fit the existing architecture.

## Before you start

- Read [`docs/architecture.md`](docs/architecture.md) and
  [`docs/evaluation-methodology.md`](docs/evaluation-methodology.md).
- Check [`docs/roadmap.md`](docs/roadmap.md) for what is planned.
- Open an issue before starting non-trivial work, so the design can be agreed
  on before code is written.

## Development setup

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

## Quality gates

All of the following must pass before a pull request is merged:

```bash
pytest
ruff check .
ruff format --check .
mypy
```

These commands must pass locally before a pull request is merged. No CI
workflow is configured, so reviewers rely on the commands and results recorded
in the pull request.

## Code guidelines

- Python 3.12+, full type annotations on public and internal APIs.
- Use `from __future__ import annotations` in modules that use forward
  references.
- Keep the core dependency-light. Optional integrations belong in
  `evalith.integrations` behind lazy imports and optional extras.
- Do not import an optional framework at module import time in core modules.
- Prefer immutable, validated models (`pydantic`) for data crossing module
  boundaries.
- Every new evaluator must state which trace fields it requires, must return
  `None` when it does not apply, and must include evidence in its result.
- Raise Evalith exceptions (`evalith.core.exceptions`) rather than bare
  `Exception` or `ValueError` at public boundaries. Preserve the original
  exception with `raise ... from exc`.
- No evaluation result may be produced without an explanation or evidence:
  scores must be traceable.

## Tests

- Put unit tests in `tests/unit`, end-to-end tests in `tests/integration`, and
  reusable payloads in `tests/fixtures`.
- Async tests use `pytest-asyncio` in `auto` mode; just write `async def`.
- Tests must not require network access. Use local fixtures and fake agents.
- Bug fixes should include a regression test that fails before the fix.

## Documentation

- Update `README.md` when behaviour or the public API changes.
- Keep the "implemented vs planned" distinction accurate. Do not describe
  roadmap items as existing features.
- Document new evaluators in `docs/evaluation-methodology.md`.

## Commits and pull requests

- Write imperative, scoped commit messages, for example
  `add tool sequence evaluator`.
- Keep pull requests focused. Separate refactors from behaviour changes.
- Fill in the pull request template, including what you verified and how.
- Add an entry to `CHANGELOG.md` under "Unreleased" for user-visible changes.

## Licensing

By contributing, you agree that your contributions are licensed under the
project's [MIT License](LICENSE).
