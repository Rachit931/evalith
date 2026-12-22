"""Tests for the adapter protocol and registry."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest

from evalith import AgentRun
from evalith.adapters import (
    TraceAdapter,
    available_adapters,
    get_adapter,
    register_adapter,
    unregister_adapter,
)
from evalith.adapters import base as adapter_base
from evalith.core.exceptions import AdapterError


class DummyAdapter:
    name = "dummy"

    def to_agent_run(self, payload: Any) -> AgentRun:
        return AgentRun(output=payload)


class SecondAdapter:
    name = "second"

    def to_agent_run(self, payload: Any) -> AgentRun:
        return AgentRun(output=payload)


@pytest.fixture(autouse=True)
def clean_registry() -> Iterator[None]:
    adapter_base._REGISTRY.clear()
    yield
    adapter_base._REGISTRY.clear()


def test_register_and_fetch_adapter() -> None:
    adapter = DummyAdapter()
    register_adapter(adapter)

    assert get_adapter("dummy") is adapter
    assert available_adapters() == ["dummy"]
    assert adapter.to_agent_run("payload").output == "payload"


def test_registry_is_sorted_and_multiple_adapters_coexist() -> None:
    register_adapter(SecondAdapter())
    register_adapter(DummyAdapter())
    assert available_adapters() == ["dummy", "second"]


def test_duplicate_registration_requires_replace() -> None:
    register_adapter(DummyAdapter())
    with pytest.raises(AdapterError, match="already registered"):
        register_adapter(DummyAdapter())

    replacement = DummyAdapter()
    register_adapter(replacement, replace=True)
    assert get_adapter("dummy") is replacement


def test_unregister_removes_adapter_and_missing_raises() -> None:
    register_adapter(DummyAdapter())
    unregister_adapter("dummy")
    assert available_adapters() == []
    with pytest.raises(AdapterError, match="no adapter registered"):
        unregister_adapter("dummy")


def test_unknown_adapter_lists_registered_names() -> None:
    register_adapter(DummyAdapter())
    with pytest.raises(AdapterError, match="registered adapters: dummy"):
        get_adapter("missing")


def test_unknown_adapter_reports_none_registered() -> None:
    with pytest.raises(AdapterError, match="registered adapters: none"):
        get_adapter("missing")


def test_invalid_adapters_are_rejected() -> None:
    class NoName:
        name = ""

        def to_agent_run(self, payload: Any) -> AgentRun:  # pragma: no cover
            return AgentRun()

    class NoMethod:
        name = "no-method"

    with pytest.raises(AdapterError, match="non-empty string 'name'"):
        register_adapter(NoName())
    with pytest.raises(AdapterError, match="must implement to_agent_run"):
        register_adapter(NoMethod())  # type: ignore[arg-type]


def test_dummy_adapter_satisfies_protocol() -> None:
    assert isinstance(DummyAdapter(), TraceAdapter)


def test_adapters_do_not_score() -> None:
    adapter = DummyAdapter()
    run = adapter.to_agent_run({"answer": 42})
    assert not hasattr(run, "score")
