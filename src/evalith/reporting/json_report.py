"""JSON serialisation of evaluation reports.

The JSON artifact includes the per-example results and the aggregate metric
summaries, so a report can be diffed between runs without recomputation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from evalith.core.result import EvaluationReport

__all__ = ["report_to_dict", "to_json", "write_json"]


def report_to_dict(report: EvaluationReport) -> dict[str, Any]:
    """Return a JSON-ready mapping of the full report."""
    payload: dict[str, Any] = report.model_dump(mode="json")
    payload["metrics"] = [metric.model_dump(mode="json") for metric in report.metrics]
    payload["summary"] = {
        "total_examples": report.total_examples,
        "passed_examples": report.passed_examples,
        "failed_examples": report.failed_examples,
        "pass_rate": report.pass_rate,
        "duration_ms": report.duration_ms,
    }
    return payload


def to_json(report: EvaluationReport, *, indent: int = 2) -> str:
    """Serialise a report to a JSON string."""
    return json.dumps(report_to_dict(report), indent=indent, ensure_ascii=False)


def write_json(report: EvaluationReport, path: str | Path, *, indent: int = 2) -> Path:
    """Write a report as JSON, creating parent directories, and return the path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(to_json(report, indent=indent) + "\n", encoding="utf-8")
    return target
