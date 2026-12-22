"""Evalith — Evaluate. Understand. Improve.

Evalith is a framework-independent evaluation framework for AI agents. It
captures execution traces and scores outcomes, trajectories, tool calls,
reliability, and performance with evidence-backed results.

This package is pre-alpha: the public API may change between 0.x releases.
"""

from __future__ import annotations

from evalith.config import EvalithConfig
from evalith.core.agent import Agent, AgentRun, CallableAgent
from evalith.core.dataset import Dataset, Example
from evalith.core.evaluation import EvaluationSuite
from evalith.core.exceptions import (
    AdapterError,
    AgentExecutionError,
    ConfigurationError,
    DatasetError,
    EvalithError,
    EvaluationError,
    EvaluatorError,
)
from evalith.core.result import (
    EvaluationCategory,
    EvaluationReport,
    EvaluationResult,
    Evidence,
    ExampleResult,
    FailureInfo,
    MetricSummary,
)
from evalith.core.trace import (
    Span,
    SpanKind,
    ToolCall,
    ToolCallStatus,
    Trace,
    TraceStatus,
    Usage,
)
from evalith.evaluators.base import EvaluationCase, Evaluator

__version__ = "0.1.0"

__all__ = [
    "AdapterError",
    "Agent",
    "AgentExecutionError",
    "AgentRun",
    "CallableAgent",
    "ConfigurationError",
    "Dataset",
    "DatasetError",
    "EvalithConfig",
    "EvalithError",
    "EvaluationCase",
    "EvaluationCategory",
    "EvaluationError",
    "EvaluationReport",
    "EvaluationResult",
    "EvaluationSuite",
    "Evaluator",
    "EvaluatorError",
    "Evidence",
    "Example",
    "ExampleResult",
    "FailureInfo",
    "MetricSummary",
    "Span",
    "SpanKind",
    "ToolCall",
    "ToolCallStatus",
    "Trace",
    "TraceStatus",
    "Usage",
    "__version__",
]
