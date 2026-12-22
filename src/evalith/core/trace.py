"""Execution trace model.

A trace is the canonical, framework-independent record of one agent execution.
It captures what the agent produced (``input``, ``expected_output``,
``output``) and how it got there (ordered ``spans`` with timestamps, tool calls,
usage, and metadata). Evaluators consume traces and never framework objects, so
evaluation logic stays independent of LangGraph, LangChain, Pydantic AI, or any
other runtime.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

__all__ = [
    "Span",
    "SpanKind",
    "ToolCall",
    "ToolCallStatus",
    "Trace",
    "TraceStatus",
    "Usage",
    "utc_now",
]


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class TraceStatus(StrEnum):
    """Terminal status of an agent execution or evaluation span."""

    SUCCESS = "success"
    FAILURE = "failure"


class SpanKind(StrEnum):
    """Category of work represented by a span."""

    AGENT = "agent"
    LLM = "llm"
    TOOL = "tool"
    RETRIEVAL = "retrieval"
    OTHER = "other"


class ToolCallStatus(StrEnum):
    """Outcome of a single tool invocation."""

    SUCCESS = "success"
    ERROR = "error"


class Usage(BaseModel):
    """Token and cost accounting for a trace.

    Every field is optional because agent runtimes report usage with different
    levels of detail; ``None`` means "not reported", not "zero".
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cost_usd: float | None = Field(default=None, ge=0)

    @property
    def total_tokens(self) -> int | None:
        """Sum of input and output tokens, or ``None`` if neither is reported."""
        if self.input_tokens is None and self.output_tokens is None:
            return None
        return (self.input_tokens or 0) + (self.output_tokens or 0)


class ToolCall(BaseModel):
    """A single tool invocation captured from agent execution."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, description="Tool identifier as seen by the agent.")
    arguments: dict[str, Any] = Field(
        default_factory=dict, description="Arguments supplied to the tool."
    )
    result: Any = Field(default=None, description="Tool output, if the tool returned.")
    status: ToolCallStatus = ToolCallStatus.SUCCESS
    error: str | None = Field(default=None, description="Error message when status is 'error'.")

    @property
    def failed(self) -> bool:
        """Whether the call errored, judged from status or a recorded error."""
        return self.status is ToolCallStatus.ERROR or self.error is not None


class Span(BaseModel):
    """One unit of work inside an execution.

    Spans are stored flat and ordered by execution; hierarchy is expressed with
    ``parent_id`` so multi-step and multi-agent runs can be reconstructed without
    nested recursive models.
    """

    model_config = ConfigDict(extra="forbid")

    span_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    parent_id: str | None = Field(
        default=None, description="Span this span is nested under, if any."
    )
    name: str = Field(min_length=1, description="Human-readable span name.")
    kind: SpanKind
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_ms: float | None = Field(default=None, ge=0)
    attributes: dict[str, Any] = Field(default_factory=dict)
    tool_call: ToolCall | None = Field(
        default=None, description="Present only when kind is 'tool'."
    )
    error: str | None = None

    @model_validator(mode="after")
    def _validate_tool_binding(self) -> Self:
        if self.kind is SpanKind.TOOL and self.tool_call is None:
            raise ValueError("tool spans must include a tool_call")
        if self.tool_call is not None and self.kind is not SpanKind.TOOL:
            raise ValueError("tool_call is only valid on spans with kind='tool'")
        return self

    @property
    def failed(self) -> bool:
        """Whether the span itself or its tool call recorded an error."""
        return self.error is not None or (self.tool_call is not None and self.tool_call.failed)

    @property
    def elapsed_ms(self) -> float | None:
        """Recorded duration, falling back to the timestamp difference."""
        if self.duration_ms is not None:
            return self.duration_ms
        if self.started_at is not None and self.ended_at is not None:
            return (self.ended_at - self.started_at).total_seconds() * 1000.0
        return None

    @classmethod
    def tool(
        cls,
        name: str,
        *,
        arguments: dict[str, Any] | None = None,
        result: Any = None,
        error: str | None = None,
        parent_id: str | None = None,
        span_id: str | None = None,
        duration_ms: float | None = None,
        attributes: dict[str, Any] | None = None,
    ) -> Span:
        """Build a tool span, deriving tool status from ``error``."""
        status = ToolCallStatus.ERROR if error is not None else ToolCallStatus.SUCCESS
        return cls(
            span_id=span_id or uuid.uuid4().hex,
            parent_id=parent_id,
            name=name,
            kind=SpanKind.TOOL,
            duration_ms=duration_ms,
            attributes=attributes or {},
            tool_call=ToolCall(
                name=name,
                arguments=arguments or {},
                result=result,
                status=status,
                error=error,
            ),
            error=error,
        )


class Trace(BaseModel):
    """Complete record of a single agent execution."""

    model_config = ConfigDict(extra="forbid")

    trace_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    example_id: str | None = Field(default=None, description="Dataset example this trace answers.")
    agent_name: str | None = None
    agent_version: str | None = None

    input: Any = Field(default=None, description="Task input supplied to the agent.")
    expected_output: Any = Field(default=None, description="Reference output, when available.")
    output: Any = Field(default=None, description="Final agent output.")

    status: TraceStatus = TraceStatus.SUCCESS
    error: str | None = Field(default=None, description="Top-level failure message.")

    spans: list[Span] = Field(default_factory=list, description="Spans in execution order.")
    usage: Usage = Field(default_factory=Usage)

    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_ms: float | None = Field(default=None, ge=0)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_status(self) -> Self:
        if self.status is TraceStatus.SUCCESS and self.error is not None:
            raise ValueError("a successful trace cannot carry an error; set status='failure'")
        return self

    @property
    def failed(self) -> bool:
        """Whether the execution failed at the top level."""
        return self.status is TraceStatus.FAILURE

    @property
    def elapsed_ms(self) -> float | None:
        """Recorded duration, falling back to the timestamp difference."""
        if self.duration_ms is not None:
            return self.duration_ms
        if self.started_at is not None and self.ended_at is not None:
            return (self.ended_at - self.started_at).total_seconds() * 1000.0
        return None

    @property
    def tool_calls(self) -> list[ToolCall]:
        """All tool calls in execution order."""
        return [span.tool_call for span in self.spans if span.tool_call is not None]

    @property
    def tool_names(self) -> list[str]:
        """Names of tools invoked, in execution order."""
        return [call.name for call in self.tool_calls]

    @property
    def failed_tool_calls(self) -> list[ToolCall]:
        """Tool calls that returned an error."""
        return [call for call in self.tool_calls if call.failed]

    @property
    def step_count(self) -> int:
        """Number of recorded spans."""
        return len(self.spans)

    @property
    def root_spans(self) -> list[Span]:
        """Spans with no parent, i.e. top-level execution units."""
        ids = {span.span_id for span in self.spans}
        return [span for span in self.spans if span.parent_id is None or span.parent_id not in ids]

    def children_of(self, span_id: str) -> list[Span]:
        """Direct children of a span, in execution order."""
        return [span for span in self.spans if span.parent_id == span_id]

    def span_by_id(self, span_id: str) -> Span | None:
        """Look up a span by id."""
        return next((span for span in self.spans if span.span_id == span_id), None)
