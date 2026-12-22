"""Tests for the trace model."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from evalith import Span, SpanKind, ToolCall, ToolCallStatus, Trace, TraceStatus, Usage


def test_successful_trace_cannot_carry_an_error() -> None:
    with pytest.raises(ValidationError, match="successful trace cannot carry an error"):
        Trace(status=TraceStatus.SUCCESS, error="boom")


def test_failure_trace_requires_status_failure() -> None:
    trace = Trace(status=TraceStatus.FAILURE, error="boom")
    assert trace.failed is True
    assert trace.error == "boom"


def test_tool_span_requires_a_tool_call() -> None:
    with pytest.raises(ValidationError, match="tool spans must include a tool_call"):
        Span(name="search", kind=SpanKind.TOOL)


def test_tool_call_is_rejected_on_non_tool_span() -> None:
    with pytest.raises(ValidationError, match="tool_call is only valid"):
        Span(name="plan", kind=SpanKind.LLM, tool_call=ToolCall(name="search"))


def test_span_tool_factory_derives_status_from_error() -> None:
    span = Span.tool("search", arguments={"query": "x"}, error="timeout")
    assert span.kind is SpanKind.TOOL
    assert span.tool_call is not None
    assert span.tool_call.status is ToolCallStatus.ERROR
    assert span.failed is True
    assert span.error == "timeout"


def test_trace_derives_tool_calls_in_execution_order(successful_trace: Trace) -> None:
    assert successful_trace.tool_names == ["search"]
    assert [call.arguments["query"] for call in successful_trace.tool_calls] == [
        "capital of France"
    ]
    assert successful_trace.failed_tool_calls == []
    assert successful_trace.step_count == 3


def test_failed_tool_calls_are_reported(failing_trace: Trace) -> None:
    assert failing_trace.failed is True
    assert len(failing_trace.failed_tool_calls) == 1
    assert failing_trace.failed_tool_calls[0].error == "timeout"


def test_span_hierarchy_is_reconstructed_from_parent_ids() -> None:
    parent = Span(span_id="parent", name="agent", kind=SpanKind.AGENT)
    child = Span(
        span_id="child",
        parent_id="parent",
        name="search",
        kind=SpanKind.TOOL,
        tool_call=ToolCall(name="search"),
    )
    orphan = Span(span_id="orphan", parent_id="missing", name="orphan", kind=SpanKind.OTHER)
    trace = Trace(spans=[parent, child, orphan])

    assert [span.span_id for span in trace.root_spans] == ["parent", "orphan"]
    assert [span.span_id for span in trace.children_of("parent")] == ["child"]
    assert trace.span_by_id("child") is not None
    assert trace.span_by_id("nope") is None


def test_elapsed_ms_prefers_explicit_duration() -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    span = Span(
        name="step",
        kind=SpanKind.OTHER,
        started_at=start,
        ended_at=start + timedelta(seconds=2),
        duration_ms=15.0,
    )
    assert span.elapsed_ms == 15.0

    trace = Trace(
        started_at=start,
        ended_at=start + timedelta(milliseconds=250),
    )
    assert trace.elapsed_ms == pytest.approx(250.0)


def test_usage_total_tokens_handles_missing_sides() -> None:
    assert Usage().total_tokens is None
    assert Usage(input_tokens=10).total_tokens == 10
    assert Usage(output_tokens=5).total_tokens == 5
    assert Usage(input_tokens=10, output_tokens=5).total_tokens == 15


@pytest.mark.parametrize(
    "kwargs",
    [
        {"input_tokens": -1},
        {"output_tokens": -5},
        {"cost_usd": -0.01},
    ],
)
def test_usage_rejects_negative_values(kwargs: dict[str, float]) -> None:
    with pytest.raises(ValidationError):
        Usage(**kwargs)


def test_trace_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        Trace.model_validate({"unknown": True})


def test_trace_survives_json_round_trip(successful_trace: Trace) -> None:
    payload = successful_trace.model_dump(mode="json")
    restored = Trace.model_validate(payload)
    assert restored == successful_trace
    assert restored.model_dump(mode="json") == payload


def test_tool_call_failed_property_uses_status_or_error() -> None:
    assert ToolCall(name="a", status=ToolCallStatus.ERROR).failed is True
    assert ToolCall(name="a", error="boom").failed is True
    assert ToolCall(name="a").failed is False
