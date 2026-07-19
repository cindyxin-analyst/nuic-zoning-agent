from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from src.agent.phase7_acceptance import (
    evaluate_phase7_acceptance,
    persist_phase7_acceptance_report,
)
from src.agent.structured_zoning_pipeline import (
    run_phase7_pipeline,
)
from src.llm.phase7_baseline import (
    compare_phase7_to_baseline,
    create_approved_phase7_baseline,
)
from src.llm.structured_answer_quality import (
    evaluate_structured_zoning_answer,
)
from src.schemas.evidence_package import (
    EvidenceChunk,
    EvidencePackage,
)
from src.schemas.phase7_pipeline import (
    Phase7PipelineResult,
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
CHUNK_ID = "jackson_hill_rdp:0008"
CHUNK_TEXT = "ZONE 1: Neighborhood Mixed Use."


class FakeResponsesAPI:
    def __init__(
        self,
        response: Any,
    ) -> None:
        self.response = response

    def parse(
        self,
        **kwargs: Any,
    ) -> Any:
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
                id="resp_acceptance_test",
                model="gpt-test-snapshot",
                _request_id="req_acceptance_test",
                usage=SimpleNamespace(
                    input_tokens=100,
                    output_tokens=20,
                    total_tokens=120,
                    input_tokens_details=SimpleNamespace(
                        cached_tokens=10,
                    ),
                    output_tokens_details=SimpleNamespace(
                        reasoning_tokens=5,
                    ),
                ),
            )
        )


def make_package() -> EvidencePackage:
    return EvidencePackage(
        address=ADDRESS,
        evidence_prompt="Use only the supplied evidence.",
        requested_topics=[
            ZoningTopic.ZONE_SCOPE,
        ],
        chunks=[
            EvidenceChunk(
                chunk_id=CHUNK_ID,
                document_id="jackson_hill_rdp",
                document_title=(
                    "Jackson Hill Redevelopment Plan"
                ),
                section_title=(
                    "Zone 1 - Neighborhood Mixed Use"
                ),
                page_number=20,
                text=CHUNK_TEXT,
            )
        ],
    )


def make_answer() -> StructuredZoningAnswer:
    return StructuredZoningAnswer(
        address=ADDRESS,
        governing_document_id="jackson_hill_rdp",
        governing_document_title=(
            "Jackson Hill Redevelopment Plan"
        ),
        zone_name="Zone 1 - Neighborhood Mixed Use",
        summary="The applicable zoning scope was identified.",
        findings=[
            ZoningFinding(
                topic=ZoningTopic.ZONE_SCOPE,
                status=FindingStatus.FOUND,
                conclusion=(
                    "The property is in Zone 1 - "
                    "Neighborhood Mixed Use."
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
                        chunk_id=CHUNK_ID,
                        document_id="jackson_hill_rdp",
                        document_title=(
                            "Jackson Hill Redevelopment Plan"
                        ),
                        section_title=(
                            "Zone 1 - Neighborhood Mixed Use"
                        ),
                        page_number=20,
                        supporting_text=CHUNK_TEXT,
                    )
                ],
                confidence=ConfidenceLevel.HIGH,
                notes=[],
            )
        ],
        missing_information=[],
        warnings=[],
        overall_confidence=ConfidenceLevel.HIGH,
    )


def make_complete_inputs():
    package = make_package()
    answer = make_answer()

    quality_report = evaluate_structured_zoning_answer(
        answer,
        package=package,
    )

    baseline = create_approved_phase7_baseline(
        case_id="case_B",
        answer=answer,
        quality_report=quality_report,
        created_at_utc="2026-07-18T12:00:00+00:00",
    )

    regression_report = compare_phase7_to_baseline(
        baseline=baseline,
        answer=answer,
        quality_report=quality_report,
    )

    pipeline_result = run_phase7_pipeline(
        package,
        client=FakeOpenAIClient(answer),
        model="requested-test-model",
        baseline=baseline,
        case_id="case_B",
        run_id="acceptance_run",
        started_at_utc="2026-07-18T12:00:00+00:00",
    )

    return (
        package,
        answer,
        quality_report,
        regression_report,
        pipeline_result,
        baseline,
    )


def test_clean_run_is_accepted_without_acknowledgment() -> None:
    (
        package,
        answer,
        quality_report,
        regression_report,
        pipeline_result,
        baseline,
    ) = make_complete_inputs()

    report = evaluate_phase7_acceptance(
        package=package,
        answer=answer,
        quality_report=quality_report,
        regression_report=regression_report,
        pipeline_result=pipeline_result,
        baseline=baseline,
        archived_pipeline_result=pipeline_result.model_copy(
            deep=True
        ),
        review_acknowledged=False,
    )

    assert report.accepted is True
    assert report.requires_review is False
    assert report.error_count == 0


def test_review_condition_requires_acknowledgment() -> None:
    (
        package,
        answer,
        quality_report,
        regression_report,
        pipeline_result,
        baseline,
    ) = make_complete_inputs()

    pipeline_result = pipeline_result.model_copy(
        update={
            "duration_ms": 40_000,
        }
    )

    report = evaluate_phase7_acceptance(
        package=package,
        answer=answer,
        quality_report=quality_report,
        regression_report=regression_report,
        pipeline_result=pipeline_result,
        baseline=baseline,
        archived_pipeline_result=pipeline_result.model_copy(
            deep=True
        ),
        review_acknowledged=False,
        max_pipeline_duration_ms_warning=30_000,
    )

    assert report.accepted is False
    assert report.requires_review is True
    assert report.error_count == 0
    assert report.warning_count >= 1


def test_acknowledged_review_run_is_accepted() -> None:
    (
        package,
        answer,
        quality_report,
        regression_report,
        pipeline_result,
        baseline,
    ) = make_complete_inputs()

    pipeline_result = pipeline_result.model_copy(
        update={
            "duration_ms": 40_000,
        }
    )

    report = evaluate_phase7_acceptance(
        package=package,
        answer=answer,
        quality_report=quality_report,
        regression_report=regression_report,
        pipeline_result=pipeline_result,
        baseline=baseline,
        archived_pipeline_result=pipeline_result.model_copy(
            deep=True
        ),
        review_acknowledged=True,
        max_pipeline_duration_ms_warning=30_000,
    )

    assert report.accepted is True
    assert report.requires_review is True
    assert report.review_acknowledged is True


def test_archive_mismatch_is_blocking() -> None:
    (
        package,
        answer,
        quality_report,
        regression_report,
        pipeline_result,
        baseline,
    ) = make_complete_inputs()

    mismatched_archive = pipeline_result.model_copy(
        update={
            "run_id": "different_run",
        }
    )

    report = evaluate_phase7_acceptance(
        package=package,
        answer=answer,
        quality_report=quality_report,
        regression_report=regression_report,
        pipeline_result=pipeline_result,
        baseline=baseline,
        archived_pipeline_result=mismatched_archive,
        review_acknowledged=True,
    )

    assert report.accepted is False
    assert report.error_count >= 1

    assert any(
        check.check_id == "immutable_run_archive"
        and not check.passed
        for check in report.checks
    )


def test_standalone_answer_mismatch_is_blocking() -> None:
    (
        package,
        answer,
        quality_report,
        regression_report,
        pipeline_result,
        baseline,
    ) = make_complete_inputs()

    changed_answer = answer.model_copy(
        update={
            "summary": "Changed summary.",
        }
    )

    report = evaluate_phase7_acceptance(
        package=package,
        answer=changed_answer,
        quality_report=quality_report,
        regression_report=regression_report,
        pipeline_result=pipeline_result,
        baseline=baseline,
        archived_pipeline_result=pipeline_result.model_copy(
            deep=True
        ),
        review_acknowledged=True,
    )

    assert report.accepted is False
    assert report.error_count >= 1


def test_acceptance_report_is_persisted_and_archived(
    tmp_path,
) -> None:
    (
        package,
        answer,
        quality_report,
        regression_report,
        pipeline_result,
        baseline,
    ) = make_complete_inputs()

    report = evaluate_phase7_acceptance(
        package=package,
        answer=answer,
        quality_report=quality_report,
        regression_report=regression_report,
        pipeline_result=pipeline_result,
        baseline=baseline,
        archived_pipeline_result=pipeline_result.model_copy(
            deep=True
        ),
    )

    paths = persist_phase7_acceptance_report(
        phase7_dir=tmp_path,
        report=report,
        archive_report=True,
    )

    assert paths["acceptance_report"].exists()
    assert paths["archive_acceptance_report"].exists()
