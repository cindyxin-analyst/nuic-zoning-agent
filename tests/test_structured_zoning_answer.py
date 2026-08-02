from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.llm.structured_output_validation import (
    StructuredOutputValidationError,
    validate_structured_zoning_answer,
)
from src.schemas.structured_zoning_answer import (
    ConfidenceLevel,
    EvidenceCitation,
    FindingStatus,
    RuleValue,
    StructuredZoningAnswer,
    ZoningFinding,
    ZoningTopic,
)


def make_citation(
    chunk_id: str = "jackson_hill_rdp_chunk_001",
) -> EvidenceCitation:
    return EvidenceCitation(
        chunk_id=chunk_id,
        document_id="jackson_hill_rdp",
        document_title="Jackson Hill Redevelopment Plan",
        section_title="Zone 1 - Neighborhood Mixed Use",
        page_number=20,
        supporting_text=(
            "The supplied evidence identifies the property as being "
            "within Zone 1."
        ),
    )


def make_found_finding() -> ZoningFinding:
    return ZoningFinding(
        topic=ZoningTopic.ZONE_SCOPE,
        status=FindingStatus.FOUND,
        conclusion=(
            "The property is located in Zone 1 - Neighborhood Mixed Use."
        ),
        values=[
            RuleValue(
                name="applicable zone",
                value="Zone 1 - Neighborhood Mixed Use",
                unit=None,
                qualifier=None,
            )
        ],
        conditions=[],
        citations=[make_citation()],
        confidence=ConfidenceLevel.HIGH,
        notes=[],
    )


def make_answer(
    finding: ZoningFinding | None = None,
) -> StructuredZoningAnswer:
    return StructuredZoningAnswer(
        address="127-129 Warner Ave, Jersey City, NJ",
        governing_document_id="jackson_hill_rdp",
        governing_document_title="Jackson Hill Redevelopment Plan",
        zone_name="Zone 1 - Neighborhood Mixed Use",
        summary=(
            "The supplied evidence identifies the applicable redevelopment "
            "plan and zoning subdistrict."
        ),
        findings=[finding or make_found_finding()],
        missing_information=[],
        warnings=[],
        overall_confidence=ConfidenceLevel.HIGH,
    )


def test_structured_answer_rejects_extra_fields() -> None:
    with pytest.raises(ValidationError):
        StructuredZoningAnswer(
            address="127-129 Warner Ave, Jersey City, NJ",
            governing_document_id="jackson_hill_rdp",
            governing_document_title="Jackson Hill Redevelopment Plan",
            zone_name="Zone 1 - Neighborhood Mixed Use",
            summary="Test summary.",
            findings=[],
            missing_information=[],
            warnings=[],
            overall_confidence=ConfidenceLevel.HIGH,
            hallucinated_field="not allowed",
        )


def test_found_finding_requires_citation() -> None:
    finding = make_found_finding().model_copy(
        update={
            "citations": [],
        }
    )

    answer = make_answer(finding)

    with pytest.raises(
        StructuredOutputValidationError,
        match="status='found' but has no citations",
    ):
        validate_structured_zoning_answer(
            answer,
            allowed_chunk_ids={"jackson_hill_rdp_chunk_001"},
        )


def test_not_found_finding_cannot_contain_values() -> None:
    finding = ZoningFinding(
        topic=ZoningTopic.BUILDING_COVERAGE,
        status=FindingStatus.NOT_FOUND,
        conclusion=(
            "The supplied evidence does not establish a maximum "
            "building coverage requirement."
        ),
        values=[
            RuleValue(
                name="maximum building coverage",
                value="80%",
                unit="percent",
                qualifier=None,
            )
        ],
        conditions=[],
        citations=[],
        confidence=ConfidenceLevel.LOW,
        notes=[
            "No directly relevant building coverage evidence was supplied."
        ],
    )

    answer = make_answer(finding)

    with pytest.raises(
        StructuredOutputValidationError,
        match="contains extracted zoning values",
    ):
        validate_structured_zoning_answer(
            answer,
            allowed_chunk_ids={"jackson_hill_rdp_chunk_001"},
        )


def test_unknown_chunk_id_is_rejected() -> None:
    finding = make_found_finding().model_copy(
        update={
            "citations": [
                make_citation("invented_chunk_999"),
            ]
        }
    )

    answer = make_answer(finding)

    with pytest.raises(
        StructuredOutputValidationError,
        match="were not supplied",
    ):
        validate_structured_zoning_answer(
            answer,
            allowed_chunk_ids={"jackson_hill_rdp_chunk_001"},
        )


def test_valid_structured_answer_passes_validation() -> None:
    answer = make_answer()

    validate_structured_zoning_answer(
        answer,
        allowed_chunk_ids={"jackson_hill_rdp_chunk_001"},
    )