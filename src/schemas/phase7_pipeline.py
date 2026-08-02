from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.phase7_evaluation import (
    Phase7EvaluationReport,
)
from src.schemas.phase7_regression import (
    Phase7RegressionReport,
)
from src.schemas.structured_zoning_answer import (
    StructuredZoningAnswer,
)
from src.schemas.regulatory_assertion import RegulatoryAssertion


class Phase7PipelineSchema(BaseModel):
    """
    Base model for Phase 7 integrated-pipeline artifacts.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class Phase7PipelineStatus(str, Enum):
    """
    Final status of one integrated Phase 7 run.
    """

    COMPLETED = "completed"
    COMPLETED_WITH_REVIEW = "completed_with_review"
    QUALITY_FAILED = "quality_failed"
    REGRESSION_FAILED = "regression_failed"


class Phase7TokenUsage(Phase7PipelineSchema):
    """
    Token usage reported by the OpenAI Responses API.

    Fields are optional because fake clients, incomplete responses, or future
    providers may not expose every detail.
    """

    input_tokens: int | None = Field(
        default=None,
        ge=0,
    )

    output_tokens: int | None = Field(
        default=None,
        ge=0,
    )

    total_tokens: int | None = Field(
        default=None,
        ge=0,
    )

    cached_input_tokens: int | None = Field(
        default=None,
        ge=0,
    )

    reasoning_output_tokens: int | None = Field(
        default=None,
        ge=0,
    )


class Phase7LLMExecution(Phase7PipelineSchema):
    """
    Safe production metadata for one structured-output API call.

    No API key, complete prompt, or raw response body is stored.
    """

    provider: str = Field(
        default="openai",
        min_length=1,
    )

    requested_model: str = Field(
        min_length=1,
    )

    returned_model: str | None = None

    response_id: str | None = None

    request_id: str | None = None

    response_status: str | None = None

    duration_ms: int = Field(
        ge=0,
    )

    prompt_char_count: int = Field(
        ge=0,
    )

    openai_sdk_version: str | None = None

    usage: Phase7TokenUsage = Field(
        default_factory=Phase7TokenUsage,
    )


class Phase7ArtifactFingerprints(Phase7PipelineSchema):
    """
    SHA-256 fingerprints used to identify exact pipeline inputs.

    Fingerprints make prompt, evidence, or baseline drift visible without
    persisting another copy of sensitive/raw input text.
    """

    system_prompt_sha256: str = Field(
        min_length=64,
        max_length=64,
    )

    authoritative_prompt_sha256: str = Field(
        min_length=64,
        max_length=64,
    )

    evidence_package_sha256: str = Field(
        min_length=64,
        max_length=64,
    )

    approved_baseline_sha256: str | None = Field(
        default=None,
        min_length=64,
        max_length=64,
    )


class Phase7PipelineResult(Phase7PipelineSchema):
    """
    Complete in-memory result of one Phase 7 pipeline execution.
    """

    run_id: str = Field(
        min_length=1,
    )

    case_id: str | None = Field(
        default=None,
    )

    started_at_utc: str = Field(
        min_length=1,
    )

    completed_at_utc: str = Field(
        min_length=1,
    )

    duration_ms: int = Field(
        ge=0,
    )

    model: str = Field(
        min_length=1,
    )

    citation_validation: str = Field(
        default="strict",
        min_length=1,
    )

    status: Phase7PipelineStatus

    fingerprints: Phase7ArtifactFingerprints
    llm: Phase7LLMExecution

    answer: StructuredZoningAnswer
    regulatory_assertions: list[RegulatoryAssertion] = Field(default_factory=list)
    quality_report: Phase7EvaluationReport
    regression_report: Phase7RegressionReport | None = None


class Phase7FailureReport(Phase7PipelineSchema):
    """
    Safe diagnostic artifact for a failed Phase 7 invocation.
    """

    run_id: str = Field(
        min_length=1,
    )

    case_id: str | None = None

    started_at_utc: str = Field(
        min_length=1,
    )

    failed_at_utc: str = Field(
        min_length=1,
    )

    model: str = Field(
        min_length=1,
    )

    error_type: str = Field(
        min_length=1,
    )

    error_message: str = Field(
        min_length=1,
    )

    request_id: str | None = None

    status_code: int | None = None

    retryable: bool | None = None
