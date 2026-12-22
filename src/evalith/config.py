"""Runtime configuration.

Configuration is deliberately small: Evalith is a library, so most behaviour is
controlled by passing arguments. These values cover run-level defaults and are
loaded from ``EVALITH_*`` environment variables where convenient.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from evalith.core.exceptions import ConfigurationError

__all__ = ["EvalithConfig", "LogLevel"]

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class EvalithConfig(BaseModel):
    """Default settings for evaluation runs.

    Every field maps to an environment variable with the ``EVALITH_`` prefix,
    for example ``EVALITH_MAX_CONCURRENCY=4``.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    artifact_dir: Path = Field(
        default=Path("evalith-artifacts"),
        description="Directory for generated reports and artifacts.",
    )
    log_level: LogLevel = Field(default="INFO", description="Logging verbosity.")
    max_concurrency: int = Field(
        default=1,
        ge=1,
        description="Default number of concurrent agent executions.",
    )
    random_seed: int = Field(
        default=0,
        description="Seed recorded with experiments so runs can be traced back.",
    )
    judge_model: str | None = Field(
        default=None,
        description="Model identifier reserved for future LLM judge evaluators.",
    )
    judge_temperature: float = Field(
        default=0.0,
        ge=0.0,
        le=2.0,
        description="Sampling temperature reserved for future LLM judge evaluators.",
    )

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
        *,
        prefix: str = "EVALITH_",
    ) -> Self:
        """Build configuration from environment variables.

        Unknown ``EVALITH_*`` variables are ignored so the prefix can be shared
        with tooling; invalid values raise :class:`ConfigurationError`.
        """
        source = os.environ if environ is None else environ
        values: dict[str, Any] = {}
        for field_name in cls.model_fields:
            key = f"{prefix}{field_name.upper()}"
            raw = source.get(key)
            if raw is not None and raw != "":
                values[field_name] = raw
        try:
            return cls(**values)
        except ValidationError as exc:
            raise ConfigurationError(
                f"invalid Evalith configuration from environment: {exc}"
            ) from exc

    def describe(self) -> dict[str, Any]:
        """JSON-serialisable description suitable for report metadata."""
        return self.model_dump(mode="json")
