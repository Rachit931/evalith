"""Tests for dataset models and the JSONL loader."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from evalith import Dataset, Example
from evalith.core.exceptions import DatasetError
from evalith.datasets import load_jsonl


def test_dataset_len_iteration_and_lookup(dataset: Dataset) -> None:
    assert len(dataset) == 2
    assert [example.id for example in dataset] == ["case-1", "case-2"]
    assert dataset[0].id == "case-1"
    assert dataset.get("case-2") is not None
    assert dataset.get("missing") is None


def test_dataset_rejects_duplicate_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate example ids: dup"):
        Dataset(
            name="bad",
            examples=[Example(id="dup", input=1), Example(id="dup", input=2)],
        )


def test_example_requires_input() -> None:
    with pytest.raises(ValidationError):
        Example.model_validate({"id": "no-input"})


def test_example_normalises_list_tags_to_tuple() -> None:
    example = Example.model_validate({"id": "x", "input": "y", "tags": ["a", "b"]})
    assert example.tags == ("a", "b")
    assert example.input == "y"


def test_require_raises_dataset_error(dataset: Dataset) -> None:
    with pytest.raises(DatasetError, match="no example with id 'nope'"):
        dataset.require("nope")


def test_subset_preserves_request_order_and_rejects_unknown(dataset: Dataset) -> None:
    subset = dataset.subset(["case-2", "case-1", "case-2"])
    assert [example.id for example in subset] == ["case-2", "case-1"]
    with pytest.raises(DatasetError):
        dataset.subset(["case-1", "missing"])


def test_filter_tags_returns_matching_examples() -> None:
    dataset = Dataset(
        name="tagged",
        examples=[
            Example(id="a", input=1, tags=("smoke",)),
            Example(id="b", input=2, tags=("regression",)),
            Example(id="c", input=3, tags=("smoke", "regression")),
        ],
    )
    assert [example.id for example in dataset.filter_tags(["smoke"])] == ["a", "c"]
    assert [example.id for example in dataset.filter_tags(["nope"])] == []


def test_load_jsonl_reads_comments_and_metadata(tmp_path: Path) -> None:
    path = tmp_path / "cases.jsonl"
    path.write_text(
        "\n".join(
            [
                "# a comment",
                "",
                json.dumps({"id": "a", "input": "hello", "expected_output": "HELLO"}),
                json.dumps(
                    {
                        "id": "b",
                        "input": {"nested": True},
                        "metadata": {"max_steps": 3},
                        "tags": ["smoke"],
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )

    dataset = load_jsonl(path)

    assert dataset.name == "cases"
    assert len(dataset) == 2
    second = dataset.get("b")
    assert second is not None
    assert second.input == {"nested": True}
    assert second.metadata == {"max_steps": 3}
    assert second.tags == ("smoke",)
    assert dataset.metadata["source"] == str(path)


def test_load_jsonl_accepts_explicit_name(tmp_path: Path) -> None:
    path = tmp_path / "cases.jsonl"
    path.write_text('{"id": "a", "input": "x"}\n', encoding="utf-8")
    assert load_jsonl(path, name="custom").name == "custom"


def test_load_jsonl_reports_missing_file(tmp_path: Path) -> None:
    with pytest.raises(DatasetError, match="dataset file not found"):
        load_jsonl(tmp_path / "absent.jsonl")


def test_load_jsonl_reports_invalid_json_with_line_number(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text('{"id": "a", "input": "x"}\n{not json}\n', encoding="utf-8")
    with pytest.raises(DatasetError, match=r"bad\.jsonl:2: invalid JSON"):
        load_jsonl(path)


def test_load_jsonl_rejects_non_object_lines(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text('["not", "an", "object"]\n', encoding="utf-8")
    with pytest.raises(DatasetError, match="must be a JSON object"):
        load_jsonl(path)


def test_load_jsonl_rejects_empty_files(tmp_path: Path) -> None:
    path = tmp_path / "empty.jsonl"
    path.write_text("# only comments\n\n", encoding="utf-8")
    with pytest.raises(DatasetError, match="contains no examples"):
        load_jsonl(path)


def test_load_jsonl_surfaces_duplicate_ids(tmp_path: Path) -> None:
    path = tmp_path / "dupes.jsonl"
    path.write_text('{"id": "a", "input": 1}\n{"id": "a", "input": 2}\n', encoding="utf-8")
    with pytest.raises(DatasetError, match="duplicate example ids"):
        load_jsonl(path)


def test_dataset_from_jsonl_delegates_to_loader(tmp_path: Path) -> None:
    path = tmp_path / "cases.jsonl"
    path.write_text('{"id": "a", "input": "x"}\n', encoding="utf-8")
    dataset = Dataset.from_jsonl(path, name="delegated")
    assert dataset.name == "delegated"
    assert len(dataset) == 1
