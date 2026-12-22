"""Tests for configuration loading."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from evalith import EvalithConfig
from evalith.core.exceptions import ConfigurationError


def test_defaults_are_sane() -> None:
    config = EvalithConfig()

    assert config.artifact_dir == Path("evalith-artifacts")
    assert config.log_level == "INFO"
    assert config.max_concurrency == 1
    assert config.judge_model is None
    assert config.judge_temperature == 0.0


def test_from_env_reads_and_coerces_values() -> None:
    config = EvalithConfig.from_env(
        {
            "EVALITH_ARTIFACT_DIR": "/tmp/artifacts",
            "EVALITH_LOG_LEVEL": "DEBUG",
            "EVALITH_MAX_CONCURRENCY": "4",
            "EVALITH_JUDGE_MODEL": "judge-model",
            "EVALITH_JUDGE_TEMPERATURE": "0.2",
            "UNRELATED": "ignored",
            "EVALITH_UNKNOWN_SETTING": "ignored too",
        }
    )

    assert config.artifact_dir == Path("/tmp/artifacts")
    assert config.log_level == "DEBUG"
    assert config.max_concurrency == 4
    assert config.judge_model == "judge-model"
    assert config.judge_temperature == pytest.approx(0.2)


def test_empty_values_are_ignored() -> None:
    config = EvalithConfig.from_env({"EVALITH_JUDGE_MODEL": ""})
    assert config.judge_model is None


def test_invalid_values_raise_configuration_error() -> None:
    with pytest.raises(ConfigurationError, match="invalid Evalith configuration"):
        EvalithConfig.from_env({"EVALITH_MAX_CONCURRENCY": "0"})
    with pytest.raises(ConfigurationError):
        EvalithConfig.from_env({"EVALITH_LOG_LEVEL": "CHATTY"})


def test_supported_log_levels_are_accepted() -> None:
    for level in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
        assert EvalithConfig.from_env({"EVALITH_LOG_LEVEL": level}).log_level == level


def test_config_is_frozen() -> None:
    config = EvalithConfig()
    with pytest.raises(ValidationError):
        config.max_concurrency = 3  # type: ignore[misc]


def test_describe_is_json_safe() -> None:
    description = EvalithConfig().describe()
    assert description["artifact_dir"] == "evalith-artifacts"
    assert isinstance(description["max_concurrency"], int)


def test_unknown_fields_are_rejected_directly() -> None:
    with pytest.raises(ValidationError):
        EvalithConfig(unknown=True)  # type: ignore[call-arg]
