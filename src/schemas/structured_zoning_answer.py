from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class StrictSchema(BaseModel):
    """
    Base class for all LLM structured-output schemas.

    extra="forbid" prevents the LLM response from containing
    fields that are not explicitly defined by the application.
    """

    model_config = ConfigDict(extra="forbid")


class FindingStatus(str, Enum):
    """
    Status of a zoning finding.

    FOUND:
        The supplied evidence directly supports an answer.

    NOT_FOUND:
        The supplied evidence does not contain an answer.

    CONFLICTING:
        Multiple supplied sources appear to conflict.

    NOT_APPLICABLE:
        The zoning topic does not apply to the property or zone.
    """

    FOUND = "found"
    NOT_FOUND = "not_found"
    CONFLICTING = "conflicting"
    NOT_APPLICABLE = "not_applicable"


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ZoningTopic(str, Enum):
    """
    Supported zoning topics.

    The values intentionally match the topic names currently used
    by the Phase 6 question-decomposition and retrieval pipeline.
    """

    ZONE_SCOPE = "zonescope"
    PERMITTED_USES = "permitted_uses"
    PROHIBITED_USES = "prohibited_uses"
    CONDITIONAL_USES = "conditional_uses"
    SETBACKS = "setbacks"
    BUILDING_COVERAGE = "building_coverage"
    LOT_COVERAGE = "lot_coverage"
    BUILDING_HEIGHT = "building_height"
    DENSITY = "density"
    PARKING = "parking"
    AFFORDABLE_HOUSING = "affordable_housing"
    OTHER = "other"


class RuleValue(StrictSchema):
    """
    A normalized value extracted from a zoning rule.

    The value remains a string because zoning requirements may contain
    expressions such as:

        "10 feet"
        "20% of lot depth"
        "the greater of 10 feet or 25% of building height"

    Numeric calculations should be handled later by the deterministic
    calculation engine, not by this extraction schema.
    """

    name: str = Field(
        description=(
            "Human-readable name of the zoning value, such as "
            "'front yard setback' or 'maximum building coverage'."
        )
    )

    value: str = Field(
        description=(
            "Value exactly supported by the supplied zoning evidence. "
            "Do not calculate or infer a value that is not stated."
        )
    )

    unit: str | None = Field(
        description=(
            "Unit associated with the value, such as feet, percent, "
            "stories, dwelling units per acre, or null."
        )
    )

    qualifier: str | None = Field(
        description=(
            "Any condition or qualifier attached to the value, "
            "or null when no qualifier is stated."
        )
    )


class EvidenceCitation(StrictSchema):
    """
    Reference to one Phase 6 evidence chunk.

    Every chunk_id must later be checked against the chunks that were
    actually supplied to the model.
    """

    chunk_id: str = Field(
        description="Exact chunk identifier from the supplied evidence."
    )

    document_id: str = Field(
        description=(
            "Exact internal document identifier, such as jackson_hill_rdp."
        )
    )

    document_title: str = Field(
        description="Title of the regulatory document."
    )

    section_title: str | None = Field(
        description="Section heading associated with the evidence, or null."
    )

    page_number: int | None = Field(
        description="PDF page number associated with the evidence, or null."
    )

    supporting_text: str = Field(
    description=(
        "One short, contiguous excerpt copied from the exact supplied "
        "evidence chunk. Do not paraphrase, combine separated passages, "
        "insert ellipses, or correct the source wording."
    )
    )


class ZoningFinding(StrictSchema):
    """
    Structured answer for one zoning topic.
    """

    topic: ZoningTopic = Field(
        description="Zoning topic answered by this finding."
    )

    status: FindingStatus = Field(
        description="Whether the evidence answers the topic."
    )

    conclusion: str = Field(
        description=(
            "Concise conclusion based only on the supplied evidence. "
            "When status is not_found, clearly state that the provided "
            "evidence does not establish the requested rule."
        )
    )

    values: list[RuleValue] = Field(
        description=(
            "Normalized zoning values directly supported by the evidence. "
            "Use an empty list when no value is established."
        )
    )

    conditions: list[str] = Field(
        description=(
            "Conditions, exceptions, applicability requirements, or approval "
            "requirements associated with the finding."
        )
    )

    citations: list[EvidenceCitation] = Field(
        description=(
            "Evidence chunks that directly support the finding. "
            "Use an empty list when status is not_found."
        )
    )

    confidence: ConfidenceLevel = Field(
        description=(
            "Confidence based on the clarity and completeness of the supplied "
            "evidence, not on general knowledge."
        )
    )

    notes: list[str] = Field(
        description=(
            "Important interpretation notes, limitations, or distinctions, "
            "such as permitted use versus prohibited use."
        )
    )


class StructuredZoningAnswer(StrictSchema):
    """
    Final Phase 7 structured output returned by the LLM.
    """

    address: str = Field(
        description="Property address being analyzed."
    )

    governing_document_id: str | None = Field(
        description=(
            "Internal ID of the primary governing zoning or redevelopment "
            "document, or null if it cannot be established."
        )
    )

    governing_document_title: str | None = Field(
        description=(
            "Title of the primary governing zoning or redevelopment document, "
            "or null if it cannot be established."
        )
    )

    zone_name: str | None = Field(
        description=(
            "Applicable zone or district name, or null if it cannot be "
            "established from the supplied evidence."
        )
    )

    summary: str = Field(
        description=(
            "Evidence-grounded summary of the zoning findings. "
            "Do not include development calculations that were not requested "
            "or supported."
        )
    )

    findings: list[ZoningFinding] = Field(
        description="Structured findings for the requested zoning topics."
    )

    missing_information: list[str] = Field(
        description=(
            "Information needed to answer unresolved zoning questions."
        )
    )

    warnings: list[str] = Field(
        description=(
            "Conflicts, retrieval limitations, interpretation risks, or "
            "conditions requiring professional confirmation."
        )
    )

    overall_confidence: ConfidenceLevel = Field(
        description=(
            "Overall confidence based only on the supplied evidence package."
        )
    )