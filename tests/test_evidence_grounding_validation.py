from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from src.llm.evidence_grounding_validation import (
    EvidenceGroundingValidationError,
    validate_answer_against_evidence_package,
)
from src.llm.zoning_answer_service import (
    build_authoritative_evidence_prompt,
    canonicalize_answer_citation_supporting_text,
    generate_answer_from_evidence_package,
)
from src.schemas.evidence_package import (
    EvidenceChunk,
    EvidencePackage,
)
from src.schemas.structured_zoning_answer import (
    ConfidenceLevel,
    EvidenceCitation,
    FindingStatus,
    StructuredZoningAnswer,
    ZoningFinding,
    ZoningTopic,
)


VALID_CHUNK_ID = "jackson_hill_rdp_chunk_001"

VALID_CHUNK_TEXT = (
    "The property is located in Zone 1 - Neighborhood Mixed Use. "
    "The regulations of this zone shall apply to all properties "
    "identified on the redevelopment plan map."
)


class FakeResponsesAPI:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def parse(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.response


class FakeOpenAIClient:
    def __init__(self, response: Any) -> None:
        self.responses = FakeResponsesAPI(response)


def make_chunk(
    *,
    chunk_id: str = VALID_CHUNK_ID,
    text: str = VALID_CHUNK_TEXT,
    section_title: str | None = (
        "Zone 1 - Neighborhood Mixed Use"
    ),
    page_number: int | None = 20,
) -> EvidenceChunk:
    return EvidenceChunk(
        chunk_id=chunk_id,
        document_id="jackson_hill_rdp",
        document_title="Jackson Hill Redevelopment Plan",
        section_title=section_title,
        page_number=page_number,
        text=text,
    )


def make_package(
    *,
    requested_topics: list[ZoningTopic] | None = None,
    chunks: list[EvidenceChunk] | None = None,
) -> EvidencePackage:
    return EvidencePackage(
        address="127-129 Warner Ave, Jersey City, NJ",
        evidence_prompt=(
            "Answer the zoning questions using only the supplied "
            f"evidence chunk {VALID_CHUNK_ID}."
        ),
        requested_topics=(
            requested_topics
            if requested_topics is not None
            else [ZoningTopic.ZONE_SCOPE]
        ),
        chunks=(
            chunks
            if chunks is not None
            else [make_chunk()]
        ),
    )


def make_citation(
    **updates: Any,
) -> EvidenceCitation:
    values: dict[str, Any] = {
        "chunk_id": VALID_CHUNK_ID,
        "document_id": "jackson_hill_rdp",
        "document_title": "Jackson Hill Redevelopment Plan",
        "section_title": "Zone 1 - Neighborhood Mixed Use",
        "page_number": 20,
        "supporting_text": (
            "The property is located in Zone 1 - "
            "Neighborhood Mixed Use."
        ),
    }

    values.update(updates)

    return EvidenceCitation(**values)


def make_finding(
    *,
    topic: ZoningTopic = ZoningTopic.ZONE_SCOPE,
    citation: EvidenceCitation | None = None,
    status: FindingStatus = FindingStatus.FOUND,
) -> ZoningFinding:
    citations = []

    if status == FindingStatus.FOUND:
        citations = [
            citation or make_citation()
        ]

    return ZoningFinding(
        topic=topic,
        status=status,
        conclusion=(
            "The property is located in Zone 1 - "
            "Neighborhood Mixed Use."
        ),
        values=[],
        conditions=[],
        citations=citations,
        confidence=(
            ConfidenceLevel.HIGH
            if status == FindingStatus.FOUND
            else ConfidenceLevel.LOW
        ),
        notes=[],
    )


def make_answer(
    *,
    findings: list[ZoningFinding] | None = None,
    address: str = "127-129 Warner Ave, Jersey City, NJ",
) -> StructuredZoningAnswer:
    return StructuredZoningAnswer(
        address=address,
        governing_document_id="jackson_hill_rdp",
        governing_document_title=(
            "Jackson Hill Redevelopment Plan"
        ),
        zone_name="Zone 1 - Neighborhood Mixed Use",
        summary=(
            "The evidence identifies the applicable redevelopment "
            "plan and zoning subdistrict."
        ),
        findings=(
            findings
            if findings is not None
            else [make_finding()]
        ),
        missing_information=[],
        warnings=[],
        overall_confidence=ConfidenceLevel.HIGH,
    )


def test_evidence_package_rejects_duplicate_chunk_ids() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate evidence chunk IDs",
    ):
        make_package(
            chunks=[
                make_chunk(),
                make_chunk(),
            ]
        )


def test_evidence_package_rejects_duplicate_topics() -> None:
    with pytest.raises(
        ValidationError,
        match="Duplicate requested topics",
    ):
        make_package(
            requested_topics=[
                ZoningTopic.ZONE_SCOPE,
                ZoningTopic.ZONE_SCOPE,
            ]
        )


def test_valid_answer_passes_grounding_validation() -> None:
    validate_answer_against_evidence_package(
        make_answer(),
        package=make_package(),
    )


def test_wrong_document_id_is_rejected() -> None:
    citation = make_citation(
        document_id="invented_document",
    )

    with pytest.raises(
        EvidenceGroundingValidationError,
        match="document_id does not match",
    ):
        validate_answer_against_evidence_package(
            make_answer(
                findings=[
                    make_finding(citation=citation),
                ]
            ),
            package=make_package(),
        )


def test_wrong_page_number_is_rejected() -> None:
    citation = make_citation(
        page_number=999,
    )

    with pytest.raises(
        EvidenceGroundingValidationError,
        match="page_number does not match",
    ):
        validate_answer_against_evidence_package(
            make_answer(
                findings=[
                    make_finding(citation=citation),
                ]
            ),
            package=make_package(),
        )


def test_direct_validator_rejects_unsupported_supporting_text() -> None:
    citation = make_citation(
        supporting_text=(
            "The maximum permitted building height is twelve stories."
        ),
    )

    with pytest.raises(
        EvidenceGroundingValidationError,
        match="supporting_text is not present",
    ):
        validate_answer_against_evidence_package(
            make_answer(
                findings=[
                    make_finding(citation=citation),
                ]
            ),
            package=make_package(),
        )


def test_missing_requested_topic_is_rejected() -> None:
    package = make_package(
        requested_topics=[
            ZoningTopic.ZONE_SCOPE,
            ZoningTopic.SETBACKS,
        ]
    )

    with pytest.raises(
        EvidenceGroundingValidationError,
        match="missing requested zoning topics",
    ):
        validate_answer_against_evidence_package(
            make_answer(),
            package=package,
        )


def test_unexpected_topic_is_rejected() -> None:
    answer = make_answer(
        findings=[
            make_finding(
                topic=ZoningTopic.ZONE_SCOPE,
            ),
            make_finding(
                topic=ZoningTopic.PARKING,
            ),
        ]
    )

    with pytest.raises(
        EvidenceGroundingValidationError,
        match="topics that were not requested",
    ):
        validate_answer_against_evidence_package(
            answer,
            package=make_package(),
        )


def test_duplicate_answer_topic_is_rejected() -> None:
    answer = make_answer(
        findings=[
            make_finding(),
            make_finding(),
        ]
    )

    with pytest.raises(
        EvidenceGroundingValidationError,
        match="duplicate findings",
    ):
        validate_answer_against_evidence_package(
            answer,
            package=make_package(),
        )


def test_known_chunk_replaces_model_supporting_text() -> None:
    original_answer = make_answer(
        findings=[
            make_finding(
                citation=make_citation(
                    supporting_text=(
                        "Model reformatted this source quotation."
                    )
                )
            )
        ]
    )

    normalized_answer = (
        canonicalize_answer_citation_supporting_text(
            original_answer,
            package=make_package(),
        )
    )

    normalized_citation = (
        normalized_answer.findings[0].citations[0]
    )

    original_citation = (
        original_answer.findings[0].citations[0]
    )

    assert normalized_citation.supporting_text == (
        VALID_CHUNK_TEXT
    )

    assert original_citation.supporting_text == (
        "Model reformatted this source quotation."
    )


def test_unknown_chunk_is_left_for_validator_to_reject() -> None:
    original_answer = make_answer(
        findings=[
            make_finding(
                citation=make_citation(
                    chunk_id="invented_chunk",
                    supporting_text="Model quotation.",
                )
            )
        ]
    )

    normalized_answer = (
        canonicalize_answer_citation_supporting_text(
            original_answer,
            package=make_package(),
        )
    )

    citation = normalized_answer.findings[0].citations[0]

    assert citation.chunk_id == "invented_chunk"
    assert citation.supporting_text == "Model quotation."


def test_canonicalization_does_not_overwrite_metadata() -> None:
    original_answer = make_answer(
        findings=[
            make_finding(
                citation=make_citation(
                    page_number=999,
                    supporting_text="Model quotation.",
                )
            )
        ]
    )

    normalized_answer = (
        canonicalize_answer_citation_supporting_text(
            original_answer,
            package=make_package(),
        )
    )

    citation = normalized_answer.findings[0].citations[0]

    assert citation.supporting_text == VALID_CHUNK_TEXT
    assert citation.page_number == 999


def test_service_uses_authoritative_prompt_and_source_text() -> None:
    model_answer = make_answer(
        findings=[
            make_finding(
                citation=make_citation(
                    supporting_text=(
                        "Model reformatted this source quotation."
                    )
                )
            )
        ]
    )

    fake_client = FakeOpenAIClient(
        SimpleNamespace(
            output_parsed=model_answer,
            status="completed",
        )
    )

    package = make_package()

    result = generate_answer_from_evidence_package(
        package,
        client=fake_client,
        model="test-zoning-model",
    )

    assert len(fake_client.responses.calls) == 1

    request = fake_client.responses.calls[0]

    assert request["model"] == "test-zoning-model"

    user_message = request["input"][1]

    assert user_message["role"] == "user"

    assert (
        "AUTHORITATIVE PHASE 7 REQUEST"
        in user_message["content"]
    )

    assert (
        "Authoritative requested topics:"
        in user_message["content"]
    )

    assert "- zonescope" in user_message["content"]

    assert (
        package.evidence_prompt
        in user_message["content"]
    )

    assert (
        result.findings[0].citations[0].supporting_text
        == VALID_CHUNK_TEXT
    )


def test_authoritative_prompt_limits_requested_topics() -> None:
    package = make_package(
        requested_topics=[
            ZoningTopic.ZONE_SCOPE,
            ZoningTopic.PERMITTED_USES,
            ZoningTopic.BUILDING_COVERAGE,
        ]
    )

    package = package.model_copy(
        update={
            "evidence_prompt": (
                "Older Phase 6 questions also mention parking, "
                "setbacks, and building height."
            )
        }
    )

    prompt = build_authoritative_evidence_prompt(
        package
    )

    assert "- zonescope" in prompt
    assert "- permitted_uses" in prompt
    assert "- building_coverage" in prompt

    assert (
        "Do not return findings for any other topic."
        in prompt
    )

    assert (
        "Older Phase 6 questions also mention parking"
        in prompt
    )


def test_supporting_text_tolerates_pdf_typography() -> None:
    package = make_package(
        chunks=[
            make_chunk(
                text=(
                    "The “Zone 1” standard applies to "
                    "mixed–use properties."
                )
            )
        ]
    )

    citation = make_citation(
        supporting_text=(
            'The "Zone 1" standard applies to '
            "mixed-use properties."
        )
    )

    validate_answer_against_evidence_package(
        make_answer(
            findings=[
                make_finding(citation=citation),
            ]
        ),
        package=package,
    )


def test_supporting_text_tolerates_pdf_line_hyphenation() -> None:
    package = make_package(
        requested_topics=[
            ZoningTopic.PERMITTED_USES,
        ],
        chunks=[
            make_chunk(
                text=(
                    "Permitted uses include neighborhood-\n"
                    "serving retail establishments."
                ),
                section_title="Permitted Uses",
            )
        ],
    )

    citation = make_citation(
        section_title="Permitted Uses",
        supporting_text=(
            "Permitted uses include neighborhood-serving "
            "retail establishments."
        ),
    )

    validate_answer_against_evidence_package(
        make_answer(
            findings=[
                make_finding(
                    topic=ZoningTopic.PERMITTED_USES,
                    citation=citation,
                ),
            ]
        ),
        package=package,
    )


def test_supporting_text_tolerates_punctuation_differences() -> None:
    package = make_package(
        requested_topics=[
            ZoningTopic.PERMITTED_USES,
        ],
        chunks=[
            make_chunk(
                text=(
                    "Permitted uses include: retail, offices, "
                    "and residential uses."
                ),
                section_title="Permitted Uses",
            )
        ],
    )

    citation = make_citation(
        section_title="Permitted Uses",
        supporting_text=(
            "Permitted uses include retail offices and "
            "residential uses"
        ),
    )

    validate_answer_against_evidence_package(
        make_answer(
            findings=[
                make_finding(
                    topic=ZoningTopic.PERMITTED_USES,
                    citation=citation,
                ),
            ]
        ),
        package=package,
    )


def test_service_still_rejects_wrong_metadata_after_canonicalization() -> None:
    model_answer = make_answer(
        findings=[
            make_finding(
                citation=make_citation(
                    page_number=999,
                    supporting_text="Model quotation.",
                )
            )
        ]
    )

    fake_client = FakeOpenAIClient(
        SimpleNamespace(
            output_parsed=model_answer,
            status="completed",
        )
    )

    with pytest.raises(
        EvidenceGroundingValidationError,
        match="page_number does not match",
    ):
        generate_answer_from_evidence_package(
            make_package(),
            client=fake_client,
            model="test-zoning-model",
        )


def test_supporting_text_validation_can_be_skipped() -> None:
    citation = make_citation(
        supporting_text=(
            "This text is not present in the cited evidence chunk."
        )
    )

    validate_answer_against_evidence_package(
        make_answer(
            findings=[
                make_finding(citation=citation),
            ]
        ),
        package=make_package(),
        verify_supporting_text=False,
    )


def test_service_marks_metadata_only_validation() -> None:
    model_answer = make_answer(
        findings=[
            make_finding(
                citation=make_citation(
                    supporting_text=(
                        "This text is not present in the cited "
                        "evidence chunk."
                    )
                )
            )
        ]
    )

    fake_client = FakeOpenAIClient(
        SimpleNamespace(
            output_parsed=model_answer,
            status="completed",
        )
    )

    result = generate_answer_from_evidence_package(
        make_package(),
        client=fake_client,
        model="test-zoning-model",
        verify_supporting_text=False,
    )

    assert any(
        "exact supporting_text containment was not verified"
        in warning
        for warning in result.warnings
    )
