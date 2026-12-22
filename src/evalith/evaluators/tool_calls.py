"""Tool-call evaluators: did the agent use the right tools with the right inputs?

Expectations are supplied either to the evaluator constructor or through example
metadata, which keeps datasets portable between evaluator configurations:

- ``expected_tools``: ordered list of tool names the agent should call.
- ``expected_tool_arguments``: mapping of tool name to required argument values.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from evalith.core.exceptions import EvaluatorError
from evalith.core.result import EvaluationCategory, EvaluationResult, Evidence, FailureInfo
from evalith.evaluators.base import EvaluationCase, Evaluator, preview

__all__ = [
    "ToolArgumentsEvaluator",
    "ToolSequenceEvaluator",
    "ToolSuccessEvaluator",
]


def _as_name_list(value: Any, *, field: str) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, Sequence):
        names = [str(item) for item in value]
        if not names:
            raise EvaluatorError(f"example metadata {field!r} must not be empty")
        return names
    raise EvaluatorError(
        f"example metadata {field!r} must be a string or a list of strings, "
        f"got {type(value).__name__}"
    )


def _as_argument_map(value: Any, *, field: str) -> dict[str, dict[str, Any]]:
    if not isinstance(value, Mapping):
        raise EvaluatorError(
            f"example metadata {field!r} must be a mapping of tool name to arguments, "
            f"got {type(value).__name__}"
        )
    result: dict[str, dict[str, Any]] = {}
    for tool_name, arguments in value.items():
        if not isinstance(arguments, Mapping):
            raise EvaluatorError(
                f"example metadata {field!r}[{tool_name!r}] must be a mapping of arguments"
            )
        result[str(tool_name)] = dict(arguments)
    return result


def _signature(name: str, arguments: Mapping[str, Any]) -> str:
    return f"{name}({json.dumps(arguments, sort_keys=True, default=str)})"


class ToolSequenceEvaluator(Evaluator):
    """Compare the observed tool-name sequence against an expected sequence.

    By default the expectation is an ordered subsequence: expected tools must
    appear in order, and extra calls are reported in evidence but do not fail the
    result. Set ``ordered=False`` to require the same multiset of names instead.
    """

    name = "tool_calls.sequence"
    metric = "tool_sequence"
    category = EvaluationCategory.TOOL_CALLS
    description = "Presence and ordering of expected tool calls."
    requires = frozenset({"tool_calls", "metadata.expected_tools"})

    def __init__(self, expected: Sequence[str] | None = None, *, ordered: bool = True) -> None:
        self._expected = [str(name) for name in expected] if expected is not None else None
        self._ordered = ordered
        if self._expected is not None and not self._expected:
            raise EvaluatorError("expected tool sequence must not be empty")

    def _expectation(self, case: EvaluationCase) -> list[str] | None:
        if self._expected is not None:
            return self._expected
        raw = case.example.metadata.get("expected_tools")
        if raw is None:
            return None
        return _as_name_list(raw, field="expected_tools")

    def applies_to(self, case: EvaluationCase) -> bool:
        return bool(self._expectation(case))

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        expected = self._expectation(case)
        if not expected:
            return None
        actual = case.trace.tool_names

        if self._ordered:
            matched, missing, cursor = 0, [], 0
            for name in expected:
                try:
                    cursor = actual.index(name, cursor) + 1
                except ValueError:
                    missing.append(name)
                    continue
                matched += 1
        else:
            counts = Counter(actual)
            matched = 0
            missing = []
            for name in expected:
                if counts[name] > 0:
                    counts[name] -= 1
                    matched += 1
                else:
                    missing.append(name)

        evidence = [
            Evidence(kind="metric", description="Expected tools", data=expected),
            Evidence(kind="tool_call", description="Observed tools", data=actual),
            Evidence(
                kind="metric",
                description="Extra tool calls beyond expectation",
                data=_extra_calls(expected, actual),
            ),
        ]
        score = matched / len(expected)
        if not missing:
            return self.result(
                case,
                score=score,
                passed=True,
                explanation=(
                    f"All {len(expected)} expected tool calls observed "
                    f"({'in order' if self._ordered else 'in any order'})."
                ),
                evidence=evidence,
            )
        return self.result(
            case,
            score=score,
            passed=False,
            explanation=f"Missing {len(missing)} expected tool call(s): {', '.join(missing)}.",
            evidence=evidence,
            failure=FailureInfo(
                reason="tool_sequence_mismatch",
                message="The execution did not call the expected tools.",
                details={
                    "expected": expected,
                    "observed": actual,
                    "missing": missing,
                    "ordered": self._ordered,
                },
            ),
        )


def _extra_calls(expected: list[str], actual: list[str]) -> list[str]:
    """Calls observed beyond what the expectation accounts for, in order."""
    remaining = Counter(expected)
    extras: list[str] = []
    for name in actual:
        if remaining[name] > 0:
            remaining[name] -= 1
        else:
            extras.append(name)
    return extras


class ToolArgumentsEvaluator(Evaluator):
    """Check that observed tool calls carry the required argument values.

    A call passes when its arguments contain every required key with an equal
    value; additional arguments are allowed. Only tools that were actually called
    are checked, so missing calls are left to :class:`ToolSequenceEvaluator`.
    """

    name = "tool_calls.arguments"
    metric = "tool_arguments"
    category = EvaluationCategory.TOOL_CALLS
    description = "Required tool arguments are present and equal for expected tools."
    requires = frozenset({"tool_calls", "metadata.expected_tool_arguments"})

    def __init__(self, expected: Mapping[str, Mapping[str, Any]] | None = None) -> None:
        self._expected = {k: dict(v) for k, v in expected.items()} if expected else None

    def _expectation(self, case: EvaluationCase) -> dict[str, dict[str, Any]] | None:
        if self._expected is not None:
            return self._expected
        raw = case.example.metadata.get("expected_tool_arguments")
        if raw is None:
            return None
        return _as_argument_map(raw, field="expected_tool_arguments")

    def applies_to(self, case: EvaluationCase) -> bool:
        expected = self._expectation(case) or {}
        if not expected or not case.tool_calls:
            return False
        observed = {call.name for call in case.tool_calls}
        return bool(observed & expected.keys())

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        expected = self._expectation(case) or {}
        checked = 0
        mismatches: list[dict[str, Any]] = []
        for call in case.tool_calls:
            required = expected.get(call.name)
            if required is None:
                continue
            checked += 1
            wrong = {
                key: {"expected": value, "actual": call.arguments.get(key)}
                for key, value in required.items()
                if call.arguments.get(key) != value
            }
            if wrong:
                mismatches.append(
                    {
                        "tool": call.name,
                        "call": _signature(call.name, call.arguments),
                        "mismatches": wrong,
                    }
                )

        if checked == 0:
            return None

        evidence = [
            Evidence(
                kind="tool_call",
                description="Checked tool calls",
                data=[_signature(call.name, call.arguments) for call in case.tool_calls],
            ),
            Evidence(kind="expected_output", description="Required arguments", data=expected),
        ]
        score = (checked - len(mismatches)) / checked
        if not mismatches:
            return self.result(
                case,
                score=score,
                passed=True,
                explanation=f"All {checked} checked tool call(s) used the required arguments.",
                evidence=evidence,
            )
        return self.result(
            case,
            score=score,
            passed=False,
            explanation=(
                f"{len(mismatches)} of {checked} checked tool call(s) used wrong arguments."
            ),
            evidence=evidence,
            failure=FailureInfo(
                reason="tool_argument_mismatch",
                message="One or more tool calls did not supply the required arguments.",
                details={"mismatches": mismatches},
            ),
        )


class ToolSuccessEvaluator(Evaluator):
    """Fail when any tool call recorded an execution error."""

    name = "tool_calls.success"
    metric = "tool_success"
    category = EvaluationCategory.TOOL_CALLS
    description = "All tool calls completed without error."
    requires = frozenset({"tool_calls"})

    def applies_to(self, case: EvaluationCase) -> bool:
        return bool(case.tool_calls)

    async def evaluate(self, case: EvaluationCase) -> EvaluationResult | None:
        calls = case.tool_calls
        if not calls:
            return None
        failed = [call for call in calls if call.failed]
        evidence = [
            Evidence(
                kind="metric",
                description="Tool call outcome counts",
                data={
                    "total": len(calls),
                    "failed": len(failed),
                    "tools": [call.name for call in calls],
                },
            )
        ]
        evidence.extend(
            Evidence(
                kind="tool_call",
                description=f"Failed call: {preview(call.error or 'error', 200)}",
                data={"tool": call.name, "arguments": call.arguments, "error": call.error},
            )
            for call in failed
        )
        score = (len(calls) - len(failed)) / len(calls)
        if not failed:
            return self.result(
                case,
                score=score,
                passed=True,
                explanation=f"All {len(calls)} tool call(s) completed successfully.",
                evidence=evidence,
            )
        return self.result(
            case,
            score=score,
            passed=False,
            explanation=f"{len(failed)} of {len(calls)} tool call(s) returned errors.",
            evidence=evidence,
            failure=FailureInfo(
                reason="tool_call_failed",
                message="Tool execution failed during the run.",
                details={
                    "failed_tools": [call.name for call in failed],
                    "errors": [call.error for call in failed],
                },
            ),
        )
