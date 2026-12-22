"""Dataset model.

A dataset is an ordered collection of evaluation examples. Examples carry the
task input, an optional expected output, and arbitrary metadata that evaluators
may consult (for example ``expected_tools`` for tool-sequence checks).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from evalith.core.exceptions import DatasetError

__all__ = ["Dataset", "Example"]


class Example(BaseModel):
    """One evaluation case."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, description="Stable identifier, unique within a dataset.")
    input: Any = Field(..., description="Task input passed to the agent.")
    expected_output: Any = Field(default=None, description="Reference answer, when available.")
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Evaluator-specific expectations, e.g. expected_tools or budgets.",
    )
    tags: tuple[str, ...] = Field(default=(), description="Labels for filtering and reporting.")

    @model_validator(mode="before")
    @classmethod
    def _normalise_tags(cls, data: Any) -> Any:
        if isinstance(data, dict) and isinstance(data.get("tags"), list):
            data = {**data, "tags": tuple(data["tags"])}
        return data


class Dataset(BaseModel):
    """An ordered, uniquely-identified collection of examples."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    examples: list[Example] = Field(default_factory=list)
    description: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_unique_ids(self) -> Self:
        seen: set[str] = set()
        duplicates: list[str] = []
        for example in self.examples:
            if example.id in seen:
                duplicates.append(example.id)
            seen.add(example.id)
        if duplicates:
            raise ValueError(f"duplicate example ids: {', '.join(sorted(set(duplicates)))}")
        return self

    def __len__(self) -> int:
        return len(self.examples)

    def __iter__(self) -> Iterator[Example]:  # type: ignore[override]
        return iter(self.examples)

    def __getitem__(self, index: int) -> Example:
        return self.examples[index]

    def get(self, example_id: str) -> Example | None:
        """Return the example with ``example_id``, or ``None``."""
        return next((example for example in self.examples if example.id == example_id), None)

    def require(self, example_id: str) -> Example:
        """Return the example with ``example_id`` or raise :class:`DatasetError`."""
        example = self.get(example_id)
        if example is None:
            raise DatasetError(f"dataset {self.name!r} has no example with id {example_id!r}")
        return example

    def subset(self, example_ids: Iterable[str]) -> Dataset:
        """Return a new dataset containing only the requested ids, in request order."""
        selected: list[Example] = []
        for example_id in example_ids:
            example = self.require(example_id)
            if example not in selected:
                selected.append(example)
        return self.model_copy(update={"examples": selected})

    def filter_tags(self, tags: Iterable[str]) -> Dataset:
        """Return examples carrying any of the given tags."""
        wanted = set(tags)
        return self.model_copy(
            update={"examples": [e for e in self.examples if wanted & set(e.tags)]}
        )

    @classmethod
    def from_jsonl(cls, path: str | Path, *, name: str | None = None) -> Dataset:
        """Load a dataset from JSONL.

        The loader lives in :mod:`evalith.datasets.jsonl`; the import is local to
        keep the core model free of dependencies on the dataset package.
        """
        from evalith.datasets.jsonl import load_jsonl

        return load_jsonl(path, name=name)
