from __future__ import annotations

from src.llm.evidence_grounding_validation import (
    EvidenceGroundingValidationError,
    validate_answer_against_evidence_package,
)
from src.schemas.evidence_package import EvidencePackage
from src.schemas.phase7_evaluation import (
    Phase7EvaluationReport,
    QualityCheck,
    QualitySeverity,
)
from src.schemas.structured_zoning_answer import (
    ConfidenceLevel,
    FindingStatus,
    StructuredZoningAnswer,
    ZoningTopic,
)


_NUMERIC_RULE_TOPICS = frozenset(
    {
        ZoningTopic.SETBACKS,
        ZoningTopic.BUILDING_COVERAGE,
        ZoningTopic.LOT_COVERAGE,
        ZoningTopic.BUILDING_HEIGHT,
        ZoningTopic.DENSITY,
        ZoningTopic.PARKING,
        ZoningTopic.AFFORDABLE_HOUSING,
    }
)


def _quality_check(
    *,
    check_id: str,
    severity: QualitySeverity,
    passed: bool,
    message: str,
    topic: ZoningTopic | None = None,
) -> QualityCheck:
    return QualityCheck(
        check_id=check_id,
        severity=severity,
        passed=passed,
        message=message,
        topic=topic.value if topic is not None else None,
    )


def evaluate_structured_zoning_answer(
    answer: StructuredZoningAnswer,
    *,
    package: EvidencePackage,
) -> Phase7EvaluationReport:
    """
    Evaluate one Phase 7 answer with deterministic quality gates.

    This function does not call an LLM. It checks the already-generated
    answer against its authoritative EvidencePackage and identifies
    conditions that require manual review.

    Blocking errors
    ---------------
    - Address, topic, citation metadata, or supporting-text grounding failure.

    Review warnings
    ---------------
    - not_found or conflicting findings
    - low-confidence findings
    - numeric-rule findings with no normalized values
    - inconsistent overall confidence
    - missing governing-document or zone summary fields
    """

    checks: list[QualityCheck] = []
    unresolved_topics: list[str] = []

    try:
        validate_answer_against_evidence_package(
            answer,
            package=package,
            verify_supporting_text=True,
        )
    except EvidenceGroundingValidationError as exc:
        for index, error in enumerate(
            exc.errors,
            start=1,
        ):
            checks.append(
                _quality_check(
                    check_id=f"grounding_{index}",
                    severity=QualitySeverity.ERROR,
                    passed=False,
                    message=error,
                )
            )
    else:
        checks.append(
            _quality_check(
                check_id="grounding",
                severity=QualitySeverity.INFO,
                passed=True,
                message=(
                    "Address, requested topics, citation metadata, and "
                    "supporting-text grounding all passed."
                ),
            )
        )

    for finding in answer.findings:
        topic = finding.topic

        if finding.status == FindingStatus.NOT_FOUND:
            unresolved_topics.append(topic.value)

            checks.append(
                _quality_check(
                    check_id=f"{topic.value}_not_found",
                    severity=QualitySeverity.WARNING,
                    passed=False,
                    topic=topic,
                    message=(
                        "The supplied evidence did not establish an answer "
                        "for this requested topic."
                    ),
                )
            )

        elif finding.status == FindingStatus.CONFLICTING:
            unresolved_topics.append(topic.value)

            checks.append(
                _quality_check(
                    check_id=f"{topic.value}_conflicting",
                    severity=QualitySeverity.WARNING,
                    passed=False,
                    topic=topic,
                    message=(
                        "The supplied evidence contains materially "
                        "conflicting support for this topic."
                    ),
                )
            )

        elif finding.status == FindingStatus.NOT_APPLICABLE:
            checks.append(
                _quality_check(
                    check_id=f"{topic.value}_not_applicable",
                    severity=QualitySeverity.INFO,
                    passed=True,
                    topic=topic,
                    message=(
                        "The topic was evaluated and marked not applicable."
                    ),
                )
            )

        else:
            checks.append(
                _quality_check(
                    check_id=f"{topic.value}_found",
                    severity=QualitySeverity.INFO,
                    passed=True,
                    topic=topic,
                    message=(
                        "The topic was answered with grounded evidence."
                    ),
                )
            )

        if (
            finding.status == FindingStatus.FOUND
            and finding.confidence == ConfidenceLevel.LOW
        ):
            checks.append(
                _quality_check(
                    check_id=f"{topic.value}_low_confidence",
                    severity=QualitySeverity.WARNING,
                    passed=False,
                    topic=topic,
                    message=(
                        "The finding is marked found but has low confidence."
                    ),
                )
            )

        if (
            finding.status == FindingStatus.FOUND
            and topic in _NUMERIC_RULE_TOPICS
            and not finding.values
        ):
            checks.append(
                _quality_check(
                    check_id=f"{topic.value}_missing_values",
                    severity=QualitySeverity.WARNING,
                    passed=False,
                    topic=topic,
                    message=(
                        "A numeric or dimensional zoning topic was marked "
                        "found, but no normalized RuleValue was returned."
                    ),
                )
            )

    zone_scope_findings = [
        finding
        for finding in answer.findings
        if finding.topic == ZoningTopic.ZONE_SCOPE
        and finding.status == FindingStatus.FOUND
    ]

    if zone_scope_findings and answer.zone_name is None:
        checks.append(
            _quality_check(
                check_id="zone_name_missing",
                severity=QualitySeverity.WARNING,
                passed=False,
                topic=ZoningTopic.ZONE_SCOPE,
                message=(
                    "Zone scope was found, but the answer-level zone_name "
                    "field is null."
                ),
            )
        )

    has_found_finding = any(
        finding.status == FindingStatus.FOUND
        for finding in answer.findings
    )

    if (
        has_found_finding
        and (
            answer.governing_document_id is None
            or answer.governing_document_title is None
        )
    ):
        checks.append(
            _quality_check(
                check_id="governing_document_missing",
                severity=QualitySeverity.WARNING,
                passed=False,
                message=(
                    "At least one finding was established, but the "
                    "answer-level governing document is incomplete."
                ),
            )
        )

    if (
        unresolved_topics
        and answer.overall_confidence == ConfidenceLevel.HIGH
    ):
        checks.append(
            _quality_check(
                check_id="overall_confidence_too_high",
                severity=QualitySeverity.WARNING,
                passed=False,
                message=(
                    "The answer contains unresolved topics but reports "
                    "high overall confidence."
                ),
            )
        )

    for index, warning in enumerate(
        answer.warnings,
        start=1,
    ):
        checks.append(
            _quality_check(
                check_id=f"answer_warning_{index}",
                severity=QualitySeverity.WARNING,
                passed=False,
                message=warning,
            )
        )

    error_count = sum(
        check.severity == QualitySeverity.ERROR
        for check in checks
    )

    warning_count = sum(
        check.severity == QualitySeverity.WARNING
        for check in checks
    )

    info_count = sum(
        check.severity == QualitySeverity.INFO
        for check in checks
    )

    passed = error_count == 0
    requires_review = warning_count > 0

    evaluated_topics = sorted(
        {
            finding.topic.value
            for finding in answer.findings
        }
    )

    unresolved_topics = sorted(
        set(unresolved_topics)
    )

    if not passed:
        summary = (
            "Phase 7 quality gate failed because one or more blocking "
            "grounding errors were detected."
        )
    elif requires_review:
        summary = (
            "Phase 7 quality gate passed, but manual review is required "
            "for unresolved, low-confidence, or incomplete findings."
        )
    else:
        summary = (
            "Phase 7 quality gate passed with no conditions requiring "
            "manual review."
        )

    return Phase7EvaluationReport(
        address=answer.address,
        passed=passed,
        requires_review=requires_review,
        error_count=error_count,
        warning_count=warning_count,
        info_count=info_count,
        evaluated_topics=evaluated_topics,
        unresolved_topics=unresolved_topics,
        checks=checks,
        summary=summary,
    )
