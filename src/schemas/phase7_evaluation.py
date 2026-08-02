from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class EvaluationSchema(BaseModel):
    """
    Base class for Phase 7 deterministic evaluation artifacts.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class QualitySeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class QualityCheck(EvaluationSchema):
    """
    Result of one deterministic Phase 7 quality check.
    """

    check_id: str = Field(
        min_length=1,
        description="Stable identifier used by tests and CI.",
    )

    severity: QualitySeverity = Field(
        description="Information, manual-review warning, or blocking error.",
    )

    passed: bool = Field(
        description="Whether this individual check passed.",
    )

    message: str = Field(
        min_length=1,
        description="Human-readable explanation of the check result.",
    )

    topic: str | None = Field(
        default=None,
        description="Related zoning topic, when applicable.",
    )


class Phase7EvaluationReport(EvaluationSchema):
    """
    Deterministic quality report for one structured zoning answer.
    """

    address: str = Field(
        min_length=1,
    )

    passed: bool = Field(
        description=(
            "True when no blocking evaluation errors were detected."
        ),
    )

    requires_review: bool = Field(
        description=(
            "True when warnings or unresolved findings require human review."
        ),
    )

    error_count: int = Field(
        ge=0,
    )

    warning_count: int = Field(
        ge=0,
    )

    info_count: int = Field(
        ge=0,
    )

    evaluated_topics: list[str] = Field(
        description="Topics represented in the structured answer.",
    )

    unresolved_topics: list[str] = Field(
        description=(
            "Topics marked not_found or conflicting and therefore unresolved."
        ),
    )

    checks: list[QualityCheck] = Field(
        description="Deterministic checks applied to the answer.",
    )

    summary: str = Field(
        min_length=1,
    )
