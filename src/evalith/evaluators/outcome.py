"""Outcome evaluators: did the agent produce the right result?

These are deterministic string comparisons against a reference output. They are
deliberately narrow: they say nothing about reasoning quality or tool usage, and
they cannot judge semantically equivalent paraphrases. Semantic and
LLM-as-a-judge outcome metrics are planned (see ``docs/roadmap.md``).
"""

from __future__ import annotations

import json
from typing import Any

from evalith.core.result import EvaluationCategory, EvaluationResult, Evidence, FailureInfo
from evalith.evaluators.base import EvaluationCase, Evaluator, preview

__all__ = ["ContainsExpectedEvaluator", "ExactMatchEvaluator"]


def _canonical(value: Any, *, case_sensitive: bool, collapse_whitespace: bool) -> str:
    """Render a value as comparable text."""
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
        except TypeError:
            text = str(value)
    text = " ".join(text.split()) if collapse_whitespace else text.strip()
    return text if case_sensitive else text.casefold()


class ExactMatchEvaluator(Evaluator):
    """Pass when the final output equals the expected output after normalisation."""

    name = "outcome.exact_match"
    metric = "exact_match"
    category = EvaluationCategory.OUTCOME
    description = "Exact comparison of the final output against the reference output."
    requires = frozenset({"output", "expected_output"})

    def __init__(self, *, case_sensitive: bool = False, collapse_whitespace: bool = True) -> None:
        self._case_sensitive = case_sensitive
        self._collapse_whitespace = collapse_whitespace

    def applies_to(self, case: EvaluationCase) -> bool:
        return case.output is not None and case.expected_output is not None

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        actual = _canonical(
            case.output,
            case_sensitive=self._case_sensitive,
            collapse_whitespace=self._collapse_whitespace,
        )
        expected = _canonical(
            case.expected_output,
            case_sensitive=self._case_sensitive,
            collapse_whitespace=self._collapse_whitespace,
        )
        matched = actual == expected
        evidence = [
            Evidence(kind="output", description="Agent output", data=preview(case.output)),
            Evidence(
                kind="expected_output",
                description="Reference output",
                data=preview(case.expected_output),
            ),
        ]
        if matched:
            return self.result(
                case,
                score=1.0,
                passed=True,
                explanation="Output matches the expected output after normalisation.",
                evidence=evidence,
            )
        return self.result(
            case,
            score=0.0,
            passed=False,
            explanation="Output does not match the expected output after normalisation.",
            evidence=evidence,
            failure=FailureInfo(
                reason="output_mismatch",
                message="Final output differs from the expected output.",
                details={
                    "expected": preview(case.expected_output),
                    "actual": preview(case.output),
                    "case_sensitive": self._case_sensitive,
                },
            ),
        )


class ContainsExpectedEvaluator(Evaluator):
    """Pass when the normalised output contains the expected substring."""

    name = "outcome.contains"
    metric = "contains"
    category = EvaluationCategory.OUTCOME
    description = "Substring containment of the reference output within the final output."
    requires = frozenset({"output", "expected_output"})

    def __init__(self, *, case_sensitive: bool = False) -> None:
        self._case_sensitive = case_sensitive

    def applies_to(self, case: EvaluationCase) -> bool:
        return case.output is not None and case.expected_output is not None

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        actual = _canonical(
            case.output, case_sensitive=self._case_sensitive, collapse_whitespace=True
        )
        expected = _canonical(
            case.expected_output, case_sensitive=self._case_sensitive, collapse_whitespace=True
        )
        evidence = [
            Evidence(kind="output", description="Agent output", data=preview(case.output)),
            Evidence(
                kind="expected_output",
                description="Required content",
                data=preview(case.expected_output),
            ),
        ]
        if expected and expected in actual:
            return self.result(
                case,
                score=1.0,
                passed=True,
                explanation="Output contains the expected content.",
                evidence=evidence,
            )
        reason = "empty_expectation" if not expected else "content_missing"
        message = (
            "The expected output is empty, so containment cannot be judged."
            if not expected
            else "Output does not contain the expected content."
        )
        return self.result(
            case,
            score=0.0,
            passed=False,
            explanation=message,
            evidence=evidence,
            failure=FailureInfo(
                reason=reason,
                message=message,
                details={"expected": preview(case.expected_output), "actual": preview(case.output)},
            ),
        )
