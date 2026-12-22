"""Exception hierarchy for Evalith.

All exceptions raised deliberately by Evalith derive from :class:`EvalithError`,
so callers can distinguish framework failures from unrelated runtime errors.
"""

from __future__ import annotations

__all__ = [
    "AdapterError",
    "AgentExecutionError",
    "ConfigurationError",
    "DatasetError",
    "EvalithError",
    "EvaluationError",
    "EvaluatorError",
]


class EvalithError(Exception):
    """Base class for every Evalith-specific exception."""


class ConfigurationError(EvalithError, ValueError):
    """Raised when configuration values are missing or invalid."""


class DatasetError(EvalithError, ValueError):
    """Raised when a dataset cannot be loaded or is internally inconsistent."""


class AdapterError(EvalithError):
    """Raised when an adapter cannot convert a framework payload."""


class EvaluationError(EvalithError, RuntimeError):
    """Raised when an evaluation run cannot be completed."""


class AgentExecutionError(EvaluationError):
    """Raised when an agent raises while being executed by the engine."""


class EvaluatorError(EvaluationError):
    """Raised when an evaluator cannot produce a result.

    Evaluators are expected to report inapplicability by returning ``None``
    instead of raising. This exception exists for genuine programming errors and
    is caught by the engine, which records the failure on the affected result
    rather than aborting the whole run.
    """
