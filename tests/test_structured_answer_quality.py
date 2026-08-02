from __future__ import annotations

from src.llm.structured_answer_quality import (
    evaluate_structured_zoning_answer,
)
from src.schemas.evidence_package import (
    EvidenceChunk,
    EvidencePackage,
)
from src.schemas.phase7_evaluation import QualitySeverity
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
CHUNK_ID = "jackson_hill_rdp:0009"

CHUNK_TEXT = (
    "Principal Permitted Uses include retail sales of goods "
    "and services."
)


def make_package(
    *,
    requested_topics: list[ZoningTopic] | None = None,
) -> EvidencePackage:
    return EvidencePackage(
        address=ADDRESS,
        evidence_prompt="Use only the supplied evidence.",
        requested_topics=(
            requested_topics
            if requested_topics is not None
            else [ZoningTopic.PERMITTED_USES]
        ),
        chunks=[
            EvidenceChunk(
                chunk_id=CHUNK_ID,
                document_id="jackson_hill_rdp",
                document_title=(
                    "Jackson Hill Redevelopment Plan"
                ),
                section_title="Principal Permitted Uses",
                page_number=20,
                text=CHUNK_TEXT,
            )
        ],
    )


def make_citation() -> EvidenceCitation:
    return EvidenceCitation(
        chunk_id=CHUNK_ID,
        document_id="jackson_hill_rdp",
        document_title="Jackson Hill Redevelopment Plan",
        section_title="Principal Permitted Uses",
        page_number=20,
        supporting_text=(
            "Principal Permitted Uses include retail sales "
            "of goods and services."
        ),
    )


def make_finding(
    *,
    topic: ZoningTopic = ZoningTopic.PERMITTED_USES,
    status: FindingStatus = FindingStatus.FOUND,
    confidence: ConfidenceLevel = ConfidenceLevel.HIGH,
    values: list[RuleValue] | None = None,
) -> ZoningFinding:
    return ZoningFinding(
        topic=topic,
        status=status,
        conclusion="The supplied evidence establishes the rule.",
        values=values or [],
        conditions=[],
        citations=(
            [make_citation()]
            if status == FindingStatus.FOUND
            else []
        ),
        confidence=confidence,
        notes=[],
    )


def make_answer(
    *,
    findings: list[ZoningFinding] | None = None,
    overall_confidence: ConfidenceLevel = ConfidenceLevel.HIGH,
    address: str = ADDRESS,
    zone_name: str | None = "Zone 1 - Neighborhood Mixed Use",
    warnings: list[str] | None = None,
) -> StructuredZoningAnswer:
    return StructuredZoningAnswer(
        address=address,
        governing_document_id="jackson_hill_rdp",
        governing_document_title=(
            "Jackson Hill Redevelopment Plan"
        ),
        zone_name=zone_name,
        summary="The supplied evidence establishes the requested rule.",
        findings=findings or [make_finding()],
        missing_information=[],
        warnings=warnings or [],
        overall_confidence=overall_confidence,
    )


def test_complete_grounded_answer_passes_without_review() -> None:
    report = evaluate_structured_zoning_answer(
        make_answer(),
        package=make_package(),
    )

    assert report.passed is True
    assert report.requires_review is False
    assert report.error_count == 0
    assert report.warning_count == 0


def test_not_found_topic_requires_review_but_is_not_blocking() -> None:
    finding = make_finding(
        status=FindingStatus.NOT_FOUND,
        confidence=ConfidenceLevel.LOW,
    )

    report = evaluate_structured_zoning_answer(
        make_answer(
            findings=[finding],
            overall_confidence=ConfidenceLevel.MEDIUM,
        ),
        package=make_package(),
    )

    assert report.passed is True
    assert report.requires_review is True
    assert report.unresolved_topics == [
        ZoningTopic.PERMITTED_USES.value
    ]


def test_conflicting_topic_requires_review() -> None:
    finding = make_finding(
        status=FindingStatus.CONFLICTING,
        confidence=ConfidenceLevel.LOW,
    )

    report = evaluate_structured_zoning_answer(
        make_answer(
            findings=[finding],
            overall_confidence=ConfidenceLevel.LOW,
        ),
        package=make_package(),
    )

    assert report.passed is True
    assert report.requires_review is True


def test_grounding_failure_is_blocking() -> None:
    wrong_answer = make_answer(
        address="Wrong Address",
    )

    report = evaluate_structured_zoning_answer(
        wrong_answer,
        package=make_package(),
    )

    assert report.passed is False
    assert report.error_count >= 1

    assert any(
        check.severity == QualitySeverity.ERROR
        for check in report.checks
    )


def test_numeric_found_finding_without_values_requires_review() -> None:
    package = make_package(
        requested_topics=[
            ZoningTopic.BUILDING_COVERAGE,
        ]
    )

    finding = make_finding(
        topic=ZoningTopic.BUILDING_COVERAGE,
        status=FindingStatus.FOUND,
    )

    report = evaluate_structured_zoning_answer(
        make_answer(
            findings=[finding],
            overall_confidence=ConfidenceLevel.MEDIUM,
        ),
        package=package,
    )

    assert report.passed is True
    assert report.requires_review is True

    assert any(
        check.check_id == "building_coverage_missing_values"
        for check in report.checks
    )


def test_numeric_found_finding_with_value_passes_value_check() -> None:
    package = make_package(
        requested_topics=[
            ZoningTopic.BUILDING_COVERAGE,
        ]
    )

    finding = make_finding(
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

    report = evaluate_structured_zoning_answer(
        make_answer(
            findings=[finding],
            overall_confidence=ConfidenceLevel.HIGH,
        ),
        package=package,
    )

    assert not any(
        check.check_id == "building_coverage_missing_values"
        for check in report.checks
    )


def test_high_overall_confidence_with_unresolved_topic_warns() -> None:
    finding = make_finding(
        status=FindingStatus.NOT_FOUND,
        confidence=ConfidenceLevel.LOW,
    )

    report = evaluate_structured_zoning_answer(
        make_answer(
            findings=[finding],
            overall_confidence=ConfidenceLevel.HIGH,
        ),
        package=make_package(),
    )

    assert any(
        check.check_id == "overall_confidence_too_high"
        for check in report.checks
    )


def test_answer_warning_is_preserved_as_review_warning() -> None:
    report = evaluate_structured_zoning_answer(
        make_answer(
            warnings=[
                "Professional zoning confirmation is recommended."
            ]
        ),
        package=make_package(),
    )

    assert report.requires_review is True

    assert any(
        check.check_id == "answer_warning_1"
        for check in report.checks
    )
