from __future__ import annotations

from src.llm.phase7_baseline import (
    compare_phase7_to_baseline,
    create_approved_phase7_baseline,
)
from src.schemas.phase7_evaluation import (
    Phase7EvaluationReport,
    QualityCheck,
    QualitySeverity,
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


def make_citation(
    chunk_id: str,
) -> EvidenceCitation:
    return EvidenceCitation(
        chunk_id=chunk_id,
        document_id="jackson_hill_rdp",
        document_title="Jackson Hill Redevelopment Plan",
        section_title="Principal Permitted Uses",
        page_number=20,
        supporting_text="Exact evidence text.",
    )


def make_finding(
    *,
    topic: ZoningTopic,
    status: FindingStatus,
    confidence: ConfidenceLevel,
    chunk_ids: list[str] | None = None,
    values: list[RuleValue] | None = None,
) -> ZoningFinding:
    return ZoningFinding(
        topic=topic,
        status=status,
        conclusion="Grounded conclusion.",
        values=values or [],
        conditions=[],
        citations=[
            make_citation(chunk_id)
            for chunk_id in (chunk_ids or [])
        ],
        confidence=confidence,
        notes=[],
    )


def make_answer(
    *,
    building_status: FindingStatus = FindingStatus.NOT_FOUND,
    permitted_chunk_ids: list[str] | None = None,
    overall_confidence: ConfidenceLevel = ConfidenceLevel.MEDIUM,
    zone_name: str | None = "Zone 1 - Neighborhood Mixed Use",
) -> StructuredZoningAnswer:
    return StructuredZoningAnswer(
        address=ADDRESS,
        governing_document_id="jackson_hill_rdp",
        governing_document_title="Jackson Hill Redevelopment Plan",
        zone_name=zone_name,
        summary="Grounded summary.",
        findings=[
            make_finding(
                topic=ZoningTopic.ZONE_SCOPE,
                status=FindingStatus.FOUND,
                confidence=ConfidenceLevel.HIGH,
                chunk_ids=["jackson_hill_rdp:0001"],
                values=[
                    RuleValue(
                        name="applicable zone",
                        value="Zone 1 - Neighborhood Mixed Use",
                        unit=None,
                        qualifier=None,
                    )
                ],
            ),
            make_finding(
                topic=ZoningTopic.PERMITTED_USES,
                status=FindingStatus.FOUND,
                confidence=ConfidenceLevel.MEDIUM,
                chunk_ids=(
                    permitted_chunk_ids
                    or ["jackson_hill_rdp:0009"]
                ),
            ),
            make_finding(
                topic=ZoningTopic.BUILDING_COVERAGE,
                status=building_status,
                confidence=ConfidenceLevel.LOW,
                chunk_ids=(
                    ["jackson_hill_rdp:0010"]
                    if building_status == FindingStatus.FOUND
                    else []
                ),
                values=(
                    [
                        RuleValue(
                            name="maximum building coverage",
                            value="80%",
                            unit="percent",
                            qualifier=None,
                        )
                    ]
                    if building_status == FindingStatus.FOUND
                    else []
                ),
            ),
        ],
        missing_information=[],
        warnings=[
            "Supplemental document was not incorporated.",
        ],
        overall_confidence=overall_confidence,
    )


def make_quality_report(
    *,
    unresolved_topics: list[str] | None = None,
    warning_ids: list[str] | None = None,
    passed: bool = True,
    error_count: int = 0,
) -> Phase7EvaluationReport:
    resolved_unresolved = (
        unresolved_topics
        if unresolved_topics is not None
        else ["building_coverage"]
    )

    resolved_warning_ids = (
        warning_ids
        if warning_ids is not None
        else [
            "building_coverage_not_found",
            "answer_warning_1",
        ]
    )

    checks = [
        QualityCheck(
            check_id="grounding",
            severity=QualitySeverity.INFO,
            passed=True,
            message="Grounding passed.",
            topic=None,
        )
    ]

    checks.extend(
        QualityCheck(
            check_id=warning_id,
            severity=QualitySeverity.WARNING,
            passed=False,
            message="Approved warning.",
            topic=None,
        )
        for warning_id in resolved_warning_ids
    )

    return Phase7EvaluationReport(
        address=ADDRESS,
        passed=passed,
        requires_review=bool(resolved_warning_ids),
        error_count=error_count,
        warning_count=len(resolved_warning_ids),
        info_count=1,
        evaluated_topics=[
            "building_coverage",
            "permitted_uses",
            "zonescope",
        ],
        unresolved_topics=resolved_unresolved,
        checks=checks,
        summary="Quality report.",
    )


def make_baseline():
    return create_approved_phase7_baseline(
        case_id="case_B",
        answer=make_answer(),
        quality_report=make_quality_report(),
        created_at_utc="2026-07-18T12:00:00+00:00",
    )


def test_create_baseline_uses_semantic_fields() -> None:
    baseline = make_baseline()

    assert baseline.case_id == "case_B"
    assert baseline.minimum_overall_confidence == (
        ConfidenceLevel.MEDIUM
    )
    assert baseline.allowed_unresolved_topics == [
        ZoningTopic.BUILDING_COVERAGE
    ]
    assert baseline.quality.maximum_warning_count == 2


def test_identical_result_passes_regression_check() -> None:
    report = compare_phase7_to_baseline(
        baseline=make_baseline(),
        answer=make_answer(),
        quality_report=make_quality_report(),
    )

    assert report.passed is True
    assert report.regression_count == 0
    assert report.review_change_count == 0


def test_zone_change_is_blocking_regression() -> None:
    report = compare_phase7_to_baseline(
        baseline=make_baseline(),
        answer=make_answer(
            zone_name="Zone 2"
        ),
        quality_report=make_quality_report(),
    )

    assert report.passed is False

    assert any(
        item.difference_id == "zone_name_changed"
        for item in report.regressions
    )


def test_confidence_drop_is_blocking_regression() -> None:
    report = compare_phase7_to_baseline(
        baseline=make_baseline(),
        answer=make_answer(
            overall_confidence=ConfidenceLevel.LOW
        ),
        quality_report=make_quality_report(),
    )

    assert report.passed is False

    assert any(
        item.difference_id == "overall_confidence_decreased"
        for item in report.regressions
    )


def test_citation_change_requires_review_not_failure() -> None:
    report = compare_phase7_to_baseline(
        baseline=make_baseline(),
        answer=make_answer(
            permitted_chunk_ids=["jackson_hill_rdp:0011"]
        ),
        quality_report=make_quality_report(),
    )

    assert report.passed is True
    assert report.review_change_count == 1

    assert (
        report.review_changes[0].difference_id
        == "permitted_uses_citations_changed"
    )


def test_new_warning_is_blocking_regression() -> None:
    report = compare_phase7_to_baseline(
        baseline=make_baseline(),
        answer=make_answer(),
        quality_report=make_quality_report(
            warning_ids=[
                "building_coverage_not_found",
                "answer_warning_1",
                "new_warning",
            ]
        ),
    )

    assert report.passed is False

    assert any(
        item.difference_id == "new_warning_new_warning"
        for item in report.regressions
    )


def test_resolving_unresolved_topic_is_improvement() -> None:
    report = compare_phase7_to_baseline(
        baseline=make_baseline(),
        answer=make_answer(
            building_status=FindingStatus.FOUND,
            overall_confidence=ConfidenceLevel.HIGH,
        ),
        quality_report=make_quality_report(
            unresolved_topics=[],
            warning_ids=["answer_warning_1"],
        ),
    )

    assert report.passed is True

    assert any(
        item.difference_id == "building_coverage_resolved"
        for item in report.improvements
    )

    assert any(
        item.difference_id
        == "building_coverage_no_longer_unresolved"
        for item in report.improvements
    )


def test_new_unresolved_topic_is_blocking_regression() -> None:
    report = compare_phase7_to_baseline(
        baseline=make_baseline(),
        answer=make_answer(),
        quality_report=make_quality_report(
            unresolved_topics=[
                "building_coverage",
                "permitted_uses",
            ],
        ),
    )

    assert report.passed is False

    assert any(
        item.difference_id
        == "permitted_uses_newly_unresolved"
        for item in report.regressions
    )
