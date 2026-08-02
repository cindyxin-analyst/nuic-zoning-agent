from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from src.agent.structured_zoning_pipeline import (
    Phase7PipelineError,
    persist_phase7_pipeline_artifacts,
    run_phase7_pipeline,
)
from src.llm.evidence_grounding_validation import (
    EvidenceGroundingValidationError,
)
from src.llm.phase7_baseline import (
    create_approved_phase7_baseline,
)
from src.llm.structured_answer_quality import (
    evaluate_structured_zoning_answer,
)
from src.llm.structured_output_validation import (
    StructuredOutputValidationError,
)
from src.schemas.evidence_package import (
    EvidenceChunk,
    EvidencePackage,
)
from src.schemas.phase7_pipeline import (
    Phase7PipelineStatus,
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


ADDRESS = "127-129 Warner Ave, Jersey City, NJ"

ZONE_CHUNK_ID = "jackson_hill_rdp:0008"

ZONE_TEXT = (
    "ZONE 1: Neighborhood Mixed Use. "
    "The purpose of this zone is to continue the existing pattern."
)


class FakeResponsesAPI:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def parse(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.response


class FakeOpenAIClient:
    def __init__(
        self,
        answer: StructuredZoningAnswer,
    ) -> None:
        self.responses = FakeResponsesAPI(
            SimpleNamespace(
                output_parsed=answer,
                status="completed",
            )
        )


def make_package(
    *,
    topics: list[ZoningTopic] | None = None,
) -> EvidencePackage:
    return EvidencePackage(
        address=ADDRESS,
        evidence_prompt="Use only the supplied evidence.",
        requested_topics=(
            topics
            if topics is not None
            else [ZoningTopic.ZONE_SCOPE]
        ),
        chunks=[
            EvidenceChunk(
                chunk_id=ZONE_CHUNK_ID,
                document_id="jackson_hill_rdp",
                document_title=(
                    "Jackson Hill Redevelopment Plan"
                ),
                section_title=(
                    "Zone 1 - Neighborhood Mixed Use"
                ),
                page_number=20,
                text=ZONE_TEXT,
            )
        ],
    )


def make_zone_finding(
    *,
    supporting_text: str = (
        "ZONE 1: Neighborhood Mixed Use."
    ),
    page_number: int = 20,
    document_id: str = "jackson_hill_rdp",
    document_title: str = (
        "Jackson Hill Redevelopment Plan"
    ),
    section_title: str | None = (
        "Zone 1 - Neighborhood Mixed Use"
    ),
    chunk_id: str = ZONE_CHUNK_ID,
) -> ZoningFinding:
    return ZoningFinding(
        topic=ZoningTopic.ZONE_SCOPE,
        status=FindingStatus.FOUND,
        conclusion=(
            "The property is in Zone 1 - Neighborhood Mixed Use."
        ),
        values=[
            RuleValue(
                name="zone name",
                value="ZONE 1: Neighborhood Mixed Use",
                unit=None,
                qualifier=None,
            )
        ],
        conditions=[],
        citations=[
            EvidenceCitation(
                chunk_id=chunk_id,
                document_id=document_id,
                document_title=document_title,
                section_title=section_title,
                page_number=page_number,
                supporting_text=supporting_text,
            )
        ],
        confidence=ConfidenceLevel.HIGH,
        notes=[],
    )


def make_answer(
    *,
    zone_name: str = "Zone 1 - Neighborhood Mixed Use",
    include_unresolved_coverage: bool = False,
    supporting_text: str = (
        "ZONE 1: Neighborhood Mixed Use."
    ),
    page_number: int = 20,
    document_id: str = "jackson_hill_rdp",
    document_title: str = (
        "Jackson Hill Redevelopment Plan"
    ),
    section_title: str | None = (
        "Zone 1 - Neighborhood Mixed Use"
    ),
    chunk_id: str = ZONE_CHUNK_ID,
) -> StructuredZoningAnswer:
    findings = [
        make_zone_finding(
            supporting_text=supporting_text,
            page_number=page_number,
            document_id=document_id,
            document_title=document_title,
            section_title=section_title,
            chunk_id=chunk_id,
        )
    ]

    if include_unresolved_coverage:
        findings.append(
            ZoningFinding(
                topic=ZoningTopic.BUILDING_COVERAGE,
                status=FindingStatus.NOT_FOUND,
                conclusion=(
                    "The supplied evidence does not establish "
                    "building coverage."
                ),
                values=[],
                conditions=[],
                citations=[],
                confidence=ConfidenceLevel.LOW,
                notes=[],
            )
        )

    return StructuredZoningAnswer(
        address=ADDRESS,
        governing_document_id="jackson_hill_rdp",
        governing_document_title=(
            "Jackson Hill Redevelopment Plan"
        ),
        zone_name=zone_name,
        summary="The applicable zoning scope was identified.",
        findings=findings,
        missing_information=[],
        warnings=[],
        overall_confidence=(
            ConfidenceLevel.MEDIUM
            if include_unresolved_coverage
            else ConfidenceLevel.HIGH
        ),
    )


def make_baseline(
    *,
    package: EvidencePackage,
    answer: StructuredZoningAnswer,
):
    quality_report = evaluate_structured_zoning_answer(
        answer,
        package=package,
    )

    return create_approved_phase7_baseline(
        case_id="case_B",
        answer=answer,
        quality_report=quality_report,
        created_at_utc="2026-07-18T12:00:00+00:00",
    )


def test_pipeline_completes_without_review() -> None:
    package = make_package()
    answer = make_answer()
    client = FakeOpenAIClient(answer)

    result = run_phase7_pipeline(
        package,
        client=client,
        model="test-model",
        case_id="case_B",
    )

    assert result.status == (
        Phase7PipelineStatus.COMPLETED
    )

    assert result.quality_report.passed is True
    assert result.quality_report.requires_review is False
    assert result.regression_report is None
    assert result.model == "test-model"
    assert result.citation_validation == "strict"


def test_pipeline_marks_unresolved_topic_for_review() -> None:
    package = make_package(
        topics=[
            ZoningTopic.ZONE_SCOPE,
            ZoningTopic.BUILDING_COVERAGE,
        ]
    )

    answer = make_answer(
        include_unresolved_coverage=True,
    )

    result = run_phase7_pipeline(
        package,
        client=FakeOpenAIClient(answer),
        model="test-model",
    )

    assert result.status == (
        Phase7PipelineStatus.COMPLETED_WITH_REVIEW
    )

    assert result.quality_report.passed is True
    assert result.quality_report.requires_review is True
    assert result.quality_report.unresolved_topics == [
        "building_coverage"
    ]


def test_pipeline_matching_baseline_passes() -> None:
    package = make_package()
    answer = make_answer()

    baseline = make_baseline(
        package=package,
        answer=answer,
    )

    result = run_phase7_pipeline(
        package,
        client=FakeOpenAIClient(answer),
        model="test-model",
        baseline=baseline,
    )

    assert result.status == (
        Phase7PipelineStatus.COMPLETED
    )

    assert result.regression_report is not None
    assert result.regression_report.passed is True
    assert result.regression_report.regression_count == 0


def test_pipeline_detects_baseline_regression() -> None:
    package = make_package()
    approved_answer = make_answer()

    baseline = make_baseline(
        package=package,
        answer=approved_answer,
    )

    changed_answer = make_answer(
        zone_name="Zone 2"
    )

    result = run_phase7_pipeline(
        package,
        client=FakeOpenAIClient(changed_answer),
        model="test-model",
        baseline=baseline,
    )

    assert result.status == (
        Phase7PipelineStatus.REGRESSION_FAILED
    )

    assert result.regression_report is not None
    assert result.regression_report.passed is False

    assert any(
        difference.difference_id == "zone_name_changed"
        for difference in result.regression_report.regressions
    )


def test_pipeline_canonicalizes_model_supporting_text() -> None:
    """
    The model may reformat or paraphrase supporting_text.

    The production service must replace it with the exact text from the
    selected authoritative evidence chunk before strict validation.
    """

    package = make_package()

    reformatted_answer = make_answer(
        supporting_text=(
            "This statement does not appear verbatim in the evidence."
        )
    )

    result = run_phase7_pipeline(
        package,
        client=FakeOpenAIClient(reformatted_answer),
        model="test-model",
    )

    citation = result.answer.findings[0].citations[0]

    assert citation.chunk_id == ZONE_CHUNK_ID
    assert citation.supporting_text == ZONE_TEXT
    assert result.quality_report.passed is True
    assert result.status == Phase7PipelineStatus.COMPLETED


def test_pipeline_still_rejects_wrong_page_number() -> None:
    """
    Canonicalization only replaces supporting_text.

    Incorrect citation metadata must still fail strict grounding.
    """

    package = make_package()

    wrong_metadata_answer = make_answer(
        supporting_text="Model quotation.",
        page_number=999,
    )

    with pytest.raises(
        EvidenceGroundingValidationError,
        match="page_number does not match",
    ):
        run_phase7_pipeline(
            package,
            client=FakeOpenAIClient(wrong_metadata_answer),
            model="test-model",
        )


def test_pipeline_still_rejects_wrong_document_id() -> None:
    package = make_package()

    wrong_metadata_answer = make_answer(
        supporting_text="Model quotation.",
        document_id="invented_document",
    )

    with pytest.raises(
        EvidenceGroundingValidationError,
        match="document_id does not match",
    ):
        run_phase7_pipeline(
            package,
            client=FakeOpenAIClient(wrong_metadata_answer),
            model="test-model",
        )


def test_pipeline_still_rejects_wrong_document_title() -> None:
    package = make_package()

    wrong_metadata_answer = make_answer(
        supporting_text="Model quotation.",
        document_title="Invented Redevelopment Plan",
    )

    with pytest.raises(
        EvidenceGroundingValidationError,
        match="document_title does not match",
    ):
        run_phase7_pipeline(
            package,
            client=FakeOpenAIClient(wrong_metadata_answer),
            model="test-model",
        )


def test_pipeline_still_rejects_wrong_section_title() -> None:
    package = make_package()

    wrong_metadata_answer = make_answer(
        supporting_text="Model quotation.",
        section_title="Invented Section",
    )

    with pytest.raises(
        EvidenceGroundingValidationError,
        match="section_title does not match",
    ):
        run_phase7_pipeline(
            package,
            client=FakeOpenAIClient(wrong_metadata_answer),
            model="test-model",
        )


def test_pipeline_rejects_unknown_chunk_id() -> None:
    """
    Unknown chunk IDs must be rejected by the structured-output
    business-rule validator before citation canonicalization runs.
    """

    package = make_package()

    invalid_answer = make_answer(
        chunk_id="invented_chunk",
        supporting_text="Model quotation.",
    )

    with pytest.raises(
        StructuredOutputValidationError,
        match="cites chunks that were not supplied",
    ):
        run_phase7_pipeline(
            package,
            client=FakeOpenAIClient(invalid_answer),
            model="test-model",
        )


def test_pipeline_rejects_case_id_baseline_mismatch() -> None:
    package = make_package()
    answer = make_answer()

    baseline = make_baseline(
        package=package,
        answer=answer,
    )

    with pytest.raises(
        Phase7PipelineError,
        match="case_id does not match",
    ):
        run_phase7_pipeline(
            package,
            client=FakeOpenAIClient(answer),
            model="test-model",
            baseline=baseline,
            case_id="different_case",
        )


def test_persist_pipeline_artifacts(
    tmp_path,
) -> None:
    package = make_package()
    answer = make_answer()

    baseline = make_baseline(
        package=package,
        answer=answer,
    )

    result = run_phase7_pipeline(
        package,
        client=FakeOpenAIClient(answer),
        model="test-model",
        baseline=baseline,
    )

    paths = persist_phase7_pipeline_artifacts(
        package=package,
        result=result,
        output_dir=tmp_path,
    )

    assert set(paths) == {
        "evidence_package",
        "structured_zoning_answer",
        "quality_report",
        "regression_report",
        "pipeline_result",
    }

    for path in paths.values():
        assert path.exists()

    stored_pipeline_result = json.loads(
        paths["pipeline_result"].read_text(
            encoding="utf-8",
        )
    )

    assert stored_pipeline_result["status"] == "completed"
    assert stored_pipeline_result["model"] == "test-model"

    stored_answer = json.loads(
        paths["structured_zoning_answer"].read_text(
            encoding="utf-8",
        )
    )

    stored_supporting_text = (
        stored_answer["findings"][0]["citations"][0][
            "supporting_text"
        ]
    )

    assert stored_supporting_text == ZONE_TEXT
