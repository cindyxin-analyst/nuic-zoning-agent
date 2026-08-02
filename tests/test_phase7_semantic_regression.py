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
DOCUMENT_ID = "jackson_hill_rdp"
DOCUMENT_TITLE = "Jackson Hill Redevelopment Plan"
ZONE_NAME = "Zone 1 - Neighborhood Mixed Use"


def _citation(
    chunk_id: str = "jackson_hill_rdp:0009",
) -> EvidenceCitation:
    return EvidenceCitation(
        chunk_id=chunk_id,
        document_id=DOCUMENT_ID,
        document_title=DOCUMENT_TITLE,
        section_title="Principal Permitted Uses",
        page_number=20,
        supporting_text="Retail Sales of Goods and Services.",
    )


def _finding(
    *,
    topic: ZoningTopic,
    status: FindingStatus = FindingStatus.FOUND,
    confidence: ConfidenceLevel = ConfidenceLevel.HIGH,
    values: list[RuleValue] | None = None,
    chunk_ids: list[str] | None = None,
) -> ZoningFinding:
    resolved_chunk_ids = (
        chunk_ids
        if chunk_ids is not None
        else ["jackson_hill_rdp:0009"]
    )

    return ZoningFinding(
        topic=topic,
        status=status,
        conclusion="Grounded conclusion.",
        values=values or [],
        conditions=[],
        citations=(
            [
                _citation(chunk_id)
                for chunk_id in resolved_chunk_ids
            ]
            if status == FindingStatus.FOUND
            else []
        ),
        confidence=confidence,
        notes=[],
    )


def _answer(
    *,
    findings: list[ZoningFinding],
    zone_name: str | None = ZONE_NAME,
    overall_confidence: ConfidenceLevel = ConfidenceLevel.HIGH,
) -> StructuredZoningAnswer:
    return StructuredZoningAnswer(
        address=ADDRESS,
        governing_document_id=DOCUMENT_ID,
        governing_document_title=DOCUMENT_TITLE,
        zone_name=zone_name,
        summary="Grounded summary.",
        findings=findings,
        missing_information=[],
        warnings=[],
        overall_confidence=overall_confidence,
    )


def _quality_report(
    *,
    topics: list[ZoningTopic],
    unresolved_topics: list[ZoningTopic] | None = None,
) -> Phase7EvaluationReport:
    unresolved = unresolved_topics or []

    checks = [
        QualityCheck(
            check_id="grounding",
            severity=QualitySeverity.INFO,
            passed=True,
            message="Grounding passed.",
            topic=None,
        )
    ]

    for topic in unresolved:
        checks.append(
            QualityCheck(
                check_id=f"{topic.value}_not_found",
                severity=QualitySeverity.WARNING,
                passed=False,
                message="Topic was not found.",
                topic=topic.value,
            )
        )

    return Phase7EvaluationReport(
        address=ADDRESS,
        passed=True,
        requires_review=bool(unresolved),
        error_count=0,
        warning_count=len(unresolved),
        info_count=1,
        evaluated_topics=sorted(
            topic.value
            for topic in topics
        ),
        unresolved_topics=sorted(
            topic.value
            for topic in unresolved
        ),
        checks=checks,
        summary="Quality report.",
    )


def _baseline(
    *,
    answer: StructuredZoningAnswer,
    quality_report: Phase7EvaluationReport,
):
    return create_approved_phase7_baseline(
        case_id="case_B",
        answer=answer,
        quality_report=quality_report,
        created_at_utc="2026-07-18T12:00:00+00:00",
    )


def test_equivalent_text_formatting_still_matches() -> None:
    baseline_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.PERMITTED_USES,
                values=[
                    RuleValue(
                        name="Principal permitted use",
                        value="a) Offices.",
                        unit=None,
                        qualifier=None,
                    ),
                    RuleValue(
                        name="Principal permitted use",
                        value="b) Retail Sales of Goods and Services.",
                        unit=None,
                        qualifier=None,
                    ),
                ],
            )
        ]
    )

    current_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.PERMITTED_USES,
                values=[
                    RuleValue(
                        name="Permitted uses",
                        value=(
                            "1) Retail Sales of Goods and Services\n"
                            "2) Offices"
                        ),
                        unit=None,
                        qualifier=None,
                    )
                ],
            )
        ]
    )

    quality = _quality_report(
        topics=[ZoningTopic.PERMITTED_USES]
    )

    report = compare_phase7_to_baseline(
        baseline=_baseline(
            answer=baseline_answer,
            quality_report=quality,
        ),
        answer=current_answer,
        quality_report=quality,
    )

    assert report.passed is True
    assert report.regression_count == 0
    assert report.review_change_count == 0


def test_substantive_text_value_change_requires_review_not_failure() -> None:
    baseline_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.PERMITTED_USES,
                values=[
                    RuleValue(
                        name="Principal permitted use",
                        value="Offices.",
                        unit=None,
                        qualifier=None,
                    ),
                    RuleValue(
                        name="Principal permitted use",
                        value="Cafes.",
                        unit=None,
                        qualifier=None,
                    ),
                ],
            )
        ]
    )

    current_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.PERMITTED_USES,
                values=[
                    RuleValue(
                        name="Permitted use",
                        value="Offices.",
                        unit=None,
                        qualifier=None,
                    )
                ],
            )
        ]
    )

    quality = _quality_report(
        topics=[ZoningTopic.PERMITTED_USES]
    )

    report = compare_phase7_to_baseline(
        baseline=_baseline(
            answer=baseline_answer,
            quality_report=quality,
        ),
        answer=current_answer,
        quality_report=quality,
    )

    assert report.passed is True
    assert report.regression_count == 0
    assert any(
        item.difference_id
        == "permitted_uses_text_values_changed"
        for item in report.review_changes
    )


def test_numeric_value_change_remains_blocking() -> None:
    baseline_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.BUILDING_COVERAGE,
                values=[
                    RuleValue(
                        name="maximum building coverage",
                        value="80%",
                        unit="percent",
                        qualifier=None,
                    )
                ],
            )
        ]
    )

    current_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.BUILDING_COVERAGE,
                values=[
                    RuleValue(
                        name="maximum building coverage",
                        value="75%",
                        unit="percent",
                        qualifier=None,
                    )
                ],
            )
        ]
    )

    quality = _quality_report(
        topics=[ZoningTopic.BUILDING_COVERAGE]
    )

    report = compare_phase7_to_baseline(
        baseline=_baseline(
            answer=baseline_answer,
            quality_report=quality,
        ),
        answer=current_answer,
        quality_report=quality,
    )

    assert report.passed is False
    assert any(
        item.difference_id
        == "building_coverage_values_changed"
        for item in report.regressions
    )


def test_unresolved_topic_becoming_found_requires_review() -> None:
    baseline_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.BUILDING_COVERAGE,
                status=FindingStatus.NOT_FOUND,
                confidence=ConfidenceLevel.LOW,
                values=[],
                chunk_ids=[],
            )
        ],
        overall_confidence=ConfidenceLevel.MEDIUM,
    )

    current_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.BUILDING_COVERAGE,
                status=FindingStatus.FOUND,
                confidence=ConfidenceLevel.MEDIUM,
                values=[
                    RuleValue(
                        name="ground floor coverage for through lots",
                        value=(
                            "For through lots, the ground floor level may "
                            "cover 100% of the lot with no yards provided."
                        ),
                        unit=None,
                        qualifier="Applies only to through lots",
                    )
                ],
                chunk_ids=["jackson_hill_rdp:0013"],
            )
        ],
        overall_confidence=ConfidenceLevel.MEDIUM,
    )

    baseline_quality = _quality_report(
        topics=[ZoningTopic.BUILDING_COVERAGE],
        unresolved_topics=[ZoningTopic.BUILDING_COVERAGE],
    )

    current_quality = _quality_report(
        topics=[ZoningTopic.BUILDING_COVERAGE],
        unresolved_topics=[],
    )

    report = compare_phase7_to_baseline(
        baseline=_baseline(
            answer=baseline_answer,
            quality_report=baseline_quality,
        ),
        answer=current_answer,
        quality_report=current_quality,
    )

    assert report.passed is True
    assert report.regression_count == 0
    assert any(
        item.difference_id
        == "building_coverage_resolution_requires_review"
        for item in report.review_changes
    )
    assert any(
        item.difference_id
        == "building_coverage_resolved"
        for item in report.improvements
    )
    assert not any(
        item.difference_id
        == "building_coverage_citations_changed"
        for item in report.review_changes
    )


def test_citation_change_remains_review_only() -> None:
    baseline_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.ZONE_SCOPE,
                values=[
                    RuleValue(
                        name="zone name",
                        value="ZONE 1: Neighborhood Mixed Use",
                        unit=None,
                        qualifier=None,
                    )
                ],
                chunk_ids=[
                    "jackson_hill_rdp:0008",
                    "jackson_hill_rdp:0009",
                ],
            )
        ]
    )

    current_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.ZONE_SCOPE,
                values=[
                    RuleValue(
                        name="zone name",
                        value="ZONE 1: Neighborhood Mixed Use",
                        unit=None,
                        qualifier=None,
                    )
                ],
                chunk_ids=["jackson_hill_rdp:0009"],
            )
        ]
    )

    quality = _quality_report(
        topics=[ZoningTopic.ZONE_SCOPE]
    )

    report = compare_phase7_to_baseline(
        baseline=_baseline(
            answer=baseline_answer,
            quality_report=quality,
        ),
        answer=current_answer,
        quality_report=quality,
    )

    assert report.passed is True
    assert any(
        item.difference_id
        == "zonescope_citations_changed"
        for item in report.review_changes
    )


def test_zone_name_change_remains_blocking() -> None:
    baseline_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.ZONE_SCOPE,
                values=[],
            )
        ]
    )

    current_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.ZONE_SCOPE,
                values=[],
            )
        ],
        zone_name="Zone 2",
    )

    quality = _quality_report(
        topics=[ZoningTopic.ZONE_SCOPE]
    )

    report = compare_phase7_to_baseline(
        baseline=_baseline(
            answer=baseline_answer,
            quality_report=quality,
        ),
        answer=current_answer,
        quality_report=quality,
    )

    assert report.passed is False
    assert any(
        item.difference_id == "zone_name_changed"
        for item in report.regressions
    )


def test_new_unresolved_topic_remains_blocking() -> None:
    baseline_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.PERMITTED_USES,
                values=[],
            )
        ]
    )

    current_answer = _answer(
        findings=[
            _finding(
                topic=ZoningTopic.PERMITTED_USES,
                status=FindingStatus.NOT_FOUND,
                confidence=ConfidenceLevel.LOW,
                values=[],
                chunk_ids=[],
            )
        ],
        overall_confidence=ConfidenceLevel.MEDIUM,
    )

    baseline_quality = _quality_report(
        topics=[ZoningTopic.PERMITTED_USES],
        unresolved_topics=[],
    )

    current_quality = _quality_report(
        topics=[ZoningTopic.PERMITTED_USES],
        unresolved_topics=[ZoningTopic.PERMITTED_USES],
    )

    report = compare_phase7_to_baseline(
        baseline=_baseline(
            answer=baseline_answer,
            quality_report=baseline_quality,
        ),
        answer=current_answer,
        quality_report=current_quality,
    )

    assert report.passed is False
    assert any(
        item.difference_id
        == "permitted_uses_newly_unresolved"
        for item in report.regressions
    )
