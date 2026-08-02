from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.structured_zoning_answer import (
    ConfidenceLevel,
    FindingStatus,
    ZoningTopic,
)


class BaselineSchema(BaseModel):
    """
    Base class for approved Phase 7 regression artifacts.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class BaselineRuleValue(BaselineSchema):
    """
    Stable representation of one normalized zoning value.
    """

    name: str = Field(min_length=1)
    value: str = Field(min_length=1)
    unit: str | None = None
    qualifier: str | None = None


class BaselineFinding(BaselineSchema):
    """
    Semantic baseline for one requested zoning topic.
    """

    topic: ZoningTopic
    status: FindingStatus

    minimum_confidence: ConfidenceLevel = Field(
        description=(
            "Future answers may have equal or higher confidence, "
            "but lower confidence is treated as a regression."
        )
    )

    values: list[BaselineRuleValue] = Field(
        description=(
            "Normalized values that must remain semantically equivalent."
        )
    )

    citation_chunk_ids: list[str] = Field(
        description=(
            "Exact evidence chunks used by the approved answer. "
            "Changes are surfaced for review."
        )
    )


class BaselineQualityExpectations(BaselineSchema):
    """
    Quality thresholds approved for this case.
    """

    must_pass: bool = True
    maximum_error_count: int = Field(default=0, ge=0)
    maximum_warning_count: int = Field(ge=0)

    allowed_warning_check_ids: list[str] = Field(
        description=(
            "Warning check IDs already reviewed and accepted. "
            "New warning IDs are treated as regressions."
        )
    )


class Phase7ApprovedBaseline(BaselineSchema):
    """
    Version-controlled semantic baseline for one Phase 7 case.
    """

    schema_version: str = Field(default="1.0", min_length=1)
    case_id: str = Field(min_length=1)
    created_at_utc: str = Field(min_length=1)

    address: str = Field(min_length=1)

    governing_document_id: str | None
    governing_document_title: str | None
    zone_name: str | None

    minimum_overall_confidence: ConfidenceLevel

    required_topics: list[ZoningTopic]
    findings: list[BaselineFinding]

    allowed_unresolved_topics: list[ZoningTopic] = Field(
        description=(
            "Topics unresolved in the approved baseline. Resolving one is "
            "an improvement; introducing a new unresolved topic is a regression."
        )
    )

    quality: BaselineQualityExpectations


class RegressionSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class RegressionDifference(BaselineSchema):
    """
    One semantic difference between the approved baseline and current run.
    """

    difference_id: str = Field(min_length=1)
    severity: RegressionSeverity
    message: str = Field(min_length=1)
    topic: ZoningTopic | None = None

    baseline_value: object | None = None
    current_value: object | None = None


class Phase7RegressionReport(BaselineSchema):
    """
    Result of comparing current Phase 7 artifacts with an approved baseline.
    """

    case_id: str = Field(min_length=1)
    passed: bool

    regression_count: int = Field(ge=0)
    review_change_count: int = Field(ge=0)
    improvement_count: int = Field(ge=0)

    regressions: list[RegressionDifference]
    review_changes: list[RegressionDifference]
    improvements: list[RegressionDifference]

    summary: str = Field(min_length=1)
