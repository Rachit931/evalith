"""JSONL dataset loading.

Each non-empty line must be a JSON object matching
:class:`~evalith.core.dataset.Example`::

    {"id": "case-1", "input": "Add 2 and 3", "expected_output": "5"}

Lines starting with ``#`` are treated as comments. Errors report the file and
line number so large datasets are practical to debug.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from evalith.core.dataset import Dataset, Example
from evalith.core.exceptions import DatasetError

__all__ = ["load_jsonl"]


def load_jsonl(path: str | Path, *, name: str | None = None) -> Dataset:
    """Load a dataset from a JSONL file.

    Args:
        path: File to read.
        name: Dataset name; defaults to the file stem.

    Raises:
        DatasetError: If the file is missing, contains invalid JSON, contains an
            invalid example, is empty, or repeats an example id.
    """
    file_path = Path(path)
    if not file_path.is_file():
        raise DatasetError(f"dataset file not found: {file_path}")

    examples: list[Example] = []
    with file_path.open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                payload: Any = json.loads(line)
            except json.JSONDecodeError as exc:
                raise DatasetError(f"{file_path}:{line_number}: invalid JSON: {exc.msg}") from exc
            if not isinstance(payload, dict):
                raise DatasetError(
                    f"{file_path}:{line_number}: each line must be a JSON object, "
                    f"got {type(payload).__name__}"
                )
            try:
                examples.append(Example.model_validate(payload))
            except ValidationError as exc:
                raise DatasetError(f"{file_path}:{line_number}: invalid example: {exc}") from exc

    if not examples:
        raise DatasetError(f"dataset file {file_path} contains no examples")

    try:
        return Dataset(
            name=name or file_path.stem,
            examples=examples,
            metadata={"source": str(file_path)},
        )
    except ValidationError as exc:
        raise DatasetError(f"{file_path}: invalid dataset: {exc}") from exc
