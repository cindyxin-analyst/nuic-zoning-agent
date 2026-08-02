from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone
import re
import unicodedata

from src.schemas.phase7_evaluation import (
    Phase7EvaluationReport,
    QualitySeverity,
)
from src.schemas.phase7_regression import (
    BaselineFinding,
    BaselineQualityExpectations,
    BaselineRuleValue,
    Phase7ApprovedBaseline,
    Phase7RegressionReport,
    RegressionDifference,
    RegressionSeverity,
)
from src.schemas.structured_zoning_answer import (
    ConfidenceLevel,
    StructuredZoningAnswer,
    ZoningTopic,
)


_CONFIDENCE_RANK: dict[ConfidenceLevel, int] = {
    ConfidenceLevel.LOW: 1,
    ConfidenceLevel.MEDIUM: 2,
    ConfidenceLevel.HIGH: 3,
}


_NUMERIC_RULE_TOPICS: frozenset[ZoningTopic] = frozenset(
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


_PUNCTUATION_TRANSLATION = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201b": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u201f": '"',
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2015": "-",
        "\u2212": "-",
    }
)


_TEXT_ITEM_SEPARATOR = "\n<NUIC_ITEM>\n"


_TEXT_ITEM_MARKER_PATTERN = re.compile(
    r"(^|[\n;])"
    r"[ \t]*"
    r"(?:"
    r"[a-z]"
    r"|"
    r"\d+"
    r"|"
    r"[ivxlcdm]+"
    r")"
    r"[.)]"
    r"[ \t]*",
    flags=re.IGNORECASE | re.MULTILINE,
)


_BULLET_PATTERN = re.compile(
    r"(^|\n)[ \t]*[•●▪◦·*-][ \t]+",
    flags=re.MULTILINE,
)


_GENERIC_TEXT_VALUE_PREFIX_PATTERN = re.compile(
    r"^(?:"
    r"principal[ \t]+permitted[ \t]+uses?"
    r"|"
    r"permitted[ \t]+uses?"
    r"|"
    r"principal[ \t]+prohibited[ \t]+uses?"
    r"|"
    r"prohibited[ \t]+uses?"
    r"|"
    r"conditional[ \t]+uses?"
    r")"
    r"(?:[ \t]+include(?:s|d)?|[ \t]+are)?"
    r"[ \t]*[:\-]?[ \t]*",
    flags=re.IGNORECASE,
)


_SHARED_QUALIFIER_PATTERN = re.compile(
    r"\bsubject[ \t]+to[ \t]+the[ \t]+requirements"
    r"[ \t]+of[ \t]+section[ \t]+"
    r"(?P<section>[a-z0-9.]+)\b",
    flags=re.IGNORECASE,
)


_TOKEN_PATTERN = re.compile(
    r"[^\W_]+",
    flags=re.UNICODE,
)


def _normalize_optional_text(
    value: str | None,
) -> str | None:
    if value is None:
        return None

    return " ".join(value.split()).casefold()


def _normalize_rule_value(
    value: BaselineRuleValue,
) -> tuple[str, str, str | None, str | None]:
    """
    Normalize one numeric or dimensional RuleValue.

    Numeric topics retain strict field-level comparison because a changed
    percentage, distance, height, density, or parking ratio is substantive.
    """

    return (
        " ".join(value.name.split()).casefold(),
        " ".join(value.value.split()).casefold(),
        (
            " ".join(value.unit.split()).casefold()
            if value.unit is not None
            else None
        ),
        (
            " ".join(value.qualifier.split()).casefold()
            if value.qualifier is not None
            else None
        ),
    )


def _sorted_rule_values(
    values: Iterable[BaselineRuleValue],
) -> list[tuple[str, str, str | None, str | None]]:
    return sorted(
        _normalize_rule_value(value)
        for value in values
    )


def _prepare_text_value(
    value: str,
) -> str:
    """
    Normalize Unicode and PDF layout while preserving source word order.
    """

    normalized = unicodedata.normalize(
        "NFKC",
        value,
    )

    normalized = normalized.translate(
        _PUNCTUATION_TRANSLATION
    )

    normalized = normalized.replace(
        "\u00ad",
        "",
    )

    normalized = normalized.replace(
        "\r\n",
        "\n",
    ).replace(
        "\r",
        "\n",
    )

    # Join a real hyphenated term split across a PDF line boundary:
    #
    #     rights-
    #     of-way
    #
    # becomes:
    #
    #     rights-of-way
    normalized = re.sub(
        r"(?<=\w)-[ \t]*\n[ \t]*(?=\w)",
        "-",
        normalized,
    )

    return normalized


def _normalize_text_fragment(
    value: str,
) -> str:
    """
    Convert one textual zoning fragment into a stable token sequence.

    The result ignores typography, punctuation, repeated whitespace, and
    generic labels such as "Principal permitted use". It does not permit
    synonym substitution or reordered words inside an individual item.
    """

    normalized = _prepare_text_value(
        value
    )

    normalized = _GENERIC_TEXT_VALUE_PREFIX_PATTERN.sub(
        "",
        normalized.strip(),
    )

    tokens = _TOKEN_PATTERN.findall(
        normalized.casefold()
    )

    return " ".join(tokens)


def _extract_shared_qualifiers(
    value: str,
) -> tuple[str, set[str]]:
    """
    Extract known shared applicability qualifiers from a value.

    LLM runs sometimes repeat the same section-level qualifier in every
    RuleValue, while another run stores it once in `qualifier`. The qualifier
    is therefore compared as a unique set rather than by occurrence count.
    """

    qualifiers: set[str] = set()

    def replace_match(
        match: re.Match[str],
    ) -> str:
        section = match.group(
            "section"
        )

        qualifier = _normalize_text_fragment(
            "subject to the requirements "
            f"of section {section}"
        )

        if qualifier:
            qualifiers.add(
                qualifier
            )

        return " "

    without_shared_qualifiers = _SHARED_QUALIFIER_PATTERN.sub(
        replace_match,
        value,
    )

    return (
        without_shared_qualifiers,
        qualifiers,
    )


def _split_text_items(
    value: str,
) -> list[str]:
    """
    Split a textual RuleValue into legal-list items.

    Splitting is limited to explicit list markers, bullets, and semicolons.
    Ordinary PDF line wrapping is retained inside the same item.
    """

    prepared = _prepare_text_value(
        value
    )

    prepared = _BULLET_PATTERN.sub(
        lambda match: (
            match.group(1)
            + _TEXT_ITEM_SEPARATOR
        ),
        prepared,
    )

    prepared = _TEXT_ITEM_MARKER_PATTERN.sub(
        lambda match: (
            match.group(1)
            + _TEXT_ITEM_SEPARATOR
        ),
        prepared,
    )

    fragments = prepared.split(
        _TEXT_ITEM_SEPARATOR
    )

    items: list[str] = []

    for fragment in fragments:
        normalized_fragment = _normalize_text_fragment(
            fragment
        )

        if normalized_fragment:
            items.append(
                normalized_fragment
            )

    return items


def _text_rule_value_signature(
    values: Iterable[BaselineRuleValue],
) -> dict[str, list[str]]:
    """
    Build a duplicate-insensitive semantic signature for text/list topics.

    Important behavior:
        - exact duplicate uses do not create a regression
        - list ordering and RuleValue segmentation do not matter
        - repeated shared qualifiers do not create a regression
        - punctuation, PDF wrapping, and list numbering do not matter
        - removing or adding a substantive list item still changes the signature

    RuleValue `name` is intentionally excluded because labels such as
    "Principal permitted use" and "Permitted use" are equivalent metadata,
    not the underlying zoning rule.
    """

    unique_items: set[str] = set()
    unique_qualifiers: set[str] = set()
    unique_units: set[str] = set()

    for value in values:
        value_without_shared_qualifiers, extracted_qualifiers = (
            _extract_shared_qualifiers(
                value.value
            )
        )

        unique_qualifiers.update(
            extracted_qualifiers
        )

        unique_items.update(
            _split_text_items(
                value_without_shared_qualifiers
            )
        )

        if value.qualifier:
            qualifier_without_shared, qualifier_matches = (
                _extract_shared_qualifiers(
                    value.qualifier
                )
            )

            unique_qualifiers.update(
                qualifier_matches
            )

            normalized_qualifier = _normalize_text_fragment(
                qualifier_without_shared
            )

            if normalized_qualifier:
                unique_qualifiers.add(
                    normalized_qualifier
                )

        if value.unit:
            normalized_unit = _normalize_text_fragment(
                value.unit
            )

            if normalized_unit:
                unique_units.add(
                    normalized_unit
                )

    return {
        "items": sorted(
            unique_items
        ),
        "qualifiers": sorted(
            unique_qualifiers
        ),
        "units": sorted(
            unique_units
        ),
    }


def _rule_values_signature(
    *,
    topic: ZoningTopic,
    values: Iterable[BaselineRuleValue],
) -> object:
    """
    Select the regression-comparison strategy by zoning topic.

    Numeric and dimensional topics remain strict. Text/list topics use
    duplicate-insensitive normalized item sets.
    """

    if topic in _NUMERIC_RULE_TOPICS:
        return _sorted_rule_values(
            values
        )

    return _text_rule_value_signature(
        values
    )


def _warning_check_ids(
    report: Phase7EvaluationReport,
) -> list[str]:
    return sorted(
        {
            check.check_id
            for check in report.checks
            if check.severity == QualitySeverity.WARNING
        }
    )


def create_approved_phase7_baseline(
    *,
    case_id: str,
    answer: StructuredZoningAnswer,
    quality_report: Phase7EvaluationReport,
    created_at_utc: str | None = None,
) -> Phase7ApprovedBaseline:
    """
    Create an approved semantic baseline from reviewed Phase 7 artifacts.

    The function intentionally excludes prose fields such as summary,
    conclusion, notes, and supporting_text. Those may vary without changing
    the legal/zoning meaning of the result.
    """

    normalized_case_id = case_id.strip()

    if not normalized_case_id:
        raise ValueError("case_id cannot be empty.")

    if not quality_report.passed:
        raise ValueError(
            "Cannot approve a Phase 7 baseline whose quality report failed."
        )

    answer_topics = {
        finding.topic
        for finding in answer.findings
    }

    report_topics = {
        ZoningTopic(topic)
        for topic in quality_report.evaluated_topics
    }

    if answer_topics != report_topics:
        raise ValueError(
            "Answer topics and quality-report evaluated topics do not match."
        )

    findings = [
        BaselineFinding(
            topic=finding.topic,
            status=finding.status,
            minimum_confidence=finding.confidence,
            values=[
                BaselineRuleValue(
                    name=value.name,
                    value=value.value,
                    unit=value.unit,
                    qualifier=value.qualifier,
                )
                for value in finding.values
            ],
            citation_chunk_ids=sorted(
                {
                    citation.chunk_id
                    for citation in finding.citations
                }
            ),
        )
        for finding in sorted(
            answer.findings,
            key=lambda item: item.topic.value,
        )
    ]

    return Phase7ApprovedBaseline(
        case_id=normalized_case_id,
        created_at_utc=(
            created_at_utc
            or datetime.now(timezone.utc).isoformat()
        ),
        address=answer.address,
        governing_document_id=answer.governing_document_id,
        governing_document_title=answer.governing_document_title,
        zone_name=answer.zone_name,
        minimum_overall_confidence=answer.overall_confidence,
        required_topics=[
            finding.topic
            for finding in findings
        ],
        findings=findings,
        allowed_unresolved_topics=[
            ZoningTopic(topic)
            for topic in sorted(
                quality_report.unresolved_topics
            )
        ],
        quality=BaselineQualityExpectations(
            must_pass=True,
            maximum_error_count=quality_report.error_count,
            maximum_warning_count=quality_report.warning_count,
            allowed_warning_check_ids=_warning_check_ids(
                quality_report
            ),
        ),
    )


def compare_phase7_to_baseline(
    *,
    baseline: Phase7ApprovedBaseline,
    answer: StructuredZoningAnswer,
    quality_report: Phase7EvaluationReport,
) -> Phase7RegressionReport:
    """
    Compare current Phase 7 artifacts against an approved semantic baseline.

    Error-level regressions fail the comparison. Warning-level changes require
    review but do not fail by themselves. Improvements are reported separately.
    """

    regressions: list[RegressionDifference] = []
    review_changes: list[RegressionDifference] = []
    improvements: list[RegressionDifference] = []

    def add_regression(
        *,
        difference_id: str,
        message: str,
        topic: ZoningTopic | None = None,
        baseline_value: object | None = None,
        current_value: object | None = None,
    ) -> None:
        regressions.append(
            RegressionDifference(
                difference_id=difference_id,
                severity=RegressionSeverity.ERROR,
                message=message,
                topic=topic,
                baseline_value=baseline_value,
                current_value=current_value,
            )
        )

    def add_review_change(
        *,
        difference_id: str,
        message: str,
        topic: ZoningTopic | None = None,
        baseline_value: object | None = None,
        current_value: object | None = None,
    ) -> None:
        review_changes.append(
            RegressionDifference(
                difference_id=difference_id,
                severity=RegressionSeverity.WARNING,
                message=message,
                topic=topic,
                baseline_value=baseline_value,
                current_value=current_value,
            )
        )

    def add_improvement(
        *,
        difference_id: str,
        message: str,
        topic: ZoningTopic | None = None,
        baseline_value: object | None = None,
        current_value: object | None = None,
    ) -> None:
        improvements.append(
            RegressionDifference(
                difference_id=difference_id,
                severity=RegressionSeverity.INFO,
                message=message,
                topic=topic,
                baseline_value=baseline_value,
                current_value=current_value,
            )
        )

    if _normalize_optional_text(answer.address) != _normalize_optional_text(
        baseline.address
    ):
        add_regression(
            difference_id="address_changed",
            message="The property address changed from the approved baseline.",
            baseline_value=baseline.address,
            current_value=answer.address,
        )

    scalar_fields = (
        (
            "governing_document_id",
            baseline.governing_document_id,
            answer.governing_document_id,
        ),
        (
            "governing_document_title",
            baseline.governing_document_title,
            answer.governing_document_title,
        ),
        (
            "zone_name",
            baseline.zone_name,
            answer.zone_name,
        ),
    )

    for field_name, baseline_value, current_value in scalar_fields:
        if _normalize_optional_text(
            baseline_value
        ) != _normalize_optional_text(
            current_value
        ):
            add_regression(
                difference_id=f"{field_name}_changed",
                message=(
                    f"The approved {field_name} changed."
                ),
                baseline_value=baseline_value,
                current_value=current_value,
            )

    if _CONFIDENCE_RANK[
        answer.overall_confidence
    ] < _CONFIDENCE_RANK[
        baseline.minimum_overall_confidence
    ]:
        add_regression(
            difference_id="overall_confidence_decreased",
            message=(
                "Overall confidence dropped below the approved minimum."
            ),
            baseline_value=baseline.minimum_overall_confidence.value,
            current_value=answer.overall_confidence.value,
        )
    elif _CONFIDENCE_RANK[
        answer.overall_confidence
    ] > _CONFIDENCE_RANK[
        baseline.minimum_overall_confidence
    ]:
        add_improvement(
            difference_id="overall_confidence_increased",
            message="Overall confidence improved.",
            baseline_value=baseline.minimum_overall_confidence.value,
            current_value=answer.overall_confidence.value,
        )

    baseline_topic_set = set(
        baseline.required_topics
    )

    current_topic_set = {
        finding.topic
        for finding in answer.findings
    }

    missing_topics = sorted(
        baseline_topic_set - current_topic_set,
        key=lambda topic: topic.value,
    )

    unexpected_topics = sorted(
        current_topic_set - baseline_topic_set,
        key=lambda topic: topic.value,
    )

    for topic in missing_topics:
        add_regression(
            difference_id=f"{topic.value}_missing",
            message="An approved required topic is missing.",
            topic=topic,
        )

    for topic in unexpected_topics:
        add_review_change(
            difference_id=f"{topic.value}_unexpected",
            message=(
                "The current answer contains a topic that was not present "
                "in the approved baseline."
            ),
            topic=topic,
        )

    baseline_findings = {
        finding.topic: finding
        for finding in baseline.findings
    }

    current_findings = {
        finding.topic: finding
        for finding in answer.findings
    }

    for topic in sorted(
        baseline_topic_set & current_topic_set,
        key=lambda value: value.value,
    ):
        baseline_finding = baseline_findings[topic]
        current_finding = current_findings[topic]

        status_resolved_as_improvement = (
            baseline_finding.status.value
            in {"not_found", "conflicting"}
            and current_finding.status.value == "found"
        )

        if current_finding.status != baseline_finding.status:
            if status_resolved_as_improvement:
                add_improvement(
                    difference_id=f"{topic.value}_resolved",
                    message=(
                        "A topic unresolved in the approved baseline "
                        "is now grounded as found."
                    ),
                    topic=topic,
                    baseline_value=baseline_finding.status.value,
                    current_value=current_finding.status.value,
                )
            else:
                add_regression(
                    difference_id=f"{topic.value}_status_changed",
                    message="The finding status changed.",
                    topic=topic,
                    baseline_value=baseline_finding.status.value,
                    current_value=current_finding.status.value,
                )

        if _CONFIDENCE_RANK[
            current_finding.confidence
        ] < _CONFIDENCE_RANK[
            baseline_finding.minimum_confidence
        ]:
            add_regression(
                difference_id=f"{topic.value}_confidence_decreased",
                message=(
                    "Finding confidence dropped below the approved minimum."
                ),
                topic=topic,
                baseline_value=baseline_finding.minimum_confidence.value,
                current_value=current_finding.confidence.value,
            )
        elif _CONFIDENCE_RANK[
            current_finding.confidence
        ] > _CONFIDENCE_RANK[
            baseline_finding.minimum_confidence
        ]:
            add_improvement(
                difference_id=f"{topic.value}_confidence_increased",
                message="Finding confidence improved.",
                topic=topic,
                baseline_value=baseline_finding.minimum_confidence.value,
                current_value=current_finding.confidence.value,
            )

        current_values = [
            BaselineRuleValue(
                name=value.name,
                value=value.value,
                unit=value.unit,
                qualifier=value.qualifier,
            )
            for value in current_finding.values
        ]

        baseline_values = _rule_values_signature(
            topic=topic,
            values=baseline_finding.values,
        )

        normalized_current_values = _rule_values_signature(
            topic=topic,
            values=current_values,
        )

        if status_resolved_as_improvement:
            add_review_change(
                difference_id=f"{topic.value}_resolution_requires_review",
                message=(
                    "A topic that was unresolved in the approved baseline "
                    "is now reported as found. Strict grounding passed, but "
                    "the new rule, qualifiers, and property applicability "
                    "must be reviewed before updating the approved baseline."
                ),
                topic=topic,
                baseline_value={
                    "status": baseline_finding.status.value,
                    "values": baseline_values,
                    "citation_chunk_ids": sorted(
                        set(baseline_finding.citation_chunk_ids)
                    ),
                },
                current_value={
                    "status": current_finding.status.value,
                    "values": normalized_current_values,
                    "citation_chunk_ids": sorted(
                        {
                            citation.chunk_id
                            for citation in current_finding.citations
                        }
                    ),
                },
            )

            if baseline_values != normalized_current_values:
                add_improvement(
                    difference_id=f"{topic.value}_values_added",
                    message=(
                        "Normalized zoning values were added when the "
                        "previously unresolved topic became found."
                    ),
                    topic=topic,
                    baseline_value=baseline_values,
                    current_value=normalized_current_values,
                )

        elif baseline_values != normalized_current_values:
            if topic in _NUMERIC_RULE_TOPICS:
                add_regression(
                    difference_id=f"{topic.value}_values_changed",
                    message=(
                        "A numeric or dimensional zoning value changed "
                        "relative to the approved baseline."
                    ),
                    topic=topic,
                    baseline_value=baseline_values,
                    current_value=normalized_current_values,
                )
            else:
                add_review_change(
                    difference_id=f"{topic.value}_text_values_changed",
                    message=(
                        "Grounded text/list values changed relative to the "
                        "approved baseline. Because LLM list extraction and "
                        "segmentation can vary between valid runs, this is a "
                        "manual-review change rather than a blocking regression."
                    ),
                    topic=topic,
                    baseline_value=baseline_values,
                    current_value=normalized_current_values,
                )

        baseline_chunk_ids = sorted(
            set(baseline_finding.citation_chunk_ids)
        )

        current_chunk_ids = sorted(
            {
                citation.chunk_id
                for citation in current_finding.citations
            }
        )

        if (
            baseline_chunk_ids != current_chunk_ids
            and not status_resolved_as_improvement
        ):
            add_review_change(
                difference_id=f"{topic.value}_citations_changed",
                message=(
                    "Citation chunk IDs changed. This may be caused by "
                    "retrieval or ingestion changes and requires review."
                ),
                topic=topic,
                baseline_value=baseline_chunk_ids,
                current_value=current_chunk_ids,
            )

    baseline_unresolved = set(
        baseline.allowed_unresolved_topics
    )

    current_unresolved = {
        ZoningTopic(topic)
        for topic in quality_report.unresolved_topics
    }

    new_unresolved = sorted(
        current_unresolved - baseline_unresolved,
        key=lambda topic: topic.value,
    )

    resolved_topics = sorted(
        baseline_unresolved - current_unresolved,
        key=lambda topic: topic.value,
    )

    for topic in new_unresolved:
        add_regression(
            difference_id=f"{topic.value}_newly_unresolved",
            message=(
                "A topic that was resolved in the approved baseline "
                "is now unresolved."
            ),
            topic=topic,
        )

    for topic in resolved_topics:
        add_improvement(
            difference_id=f"{topic.value}_no_longer_unresolved",
            message=(
                "A topic unresolved in the approved baseline is now resolved."
            ),
            topic=topic,
        )

    if baseline.quality.must_pass and not quality_report.passed:
        add_regression(
            difference_id="quality_gate_failed",
            message="The current Phase 7 quality gate failed.",
            baseline_value=True,
            current_value=quality_report.passed,
        )

    if (
        quality_report.error_count
        > baseline.quality.maximum_error_count
    ):
        add_regression(
            difference_id="quality_error_count_increased",
            message="Quality error count exceeded the approved maximum.",
            baseline_value=baseline.quality.maximum_error_count,
            current_value=quality_report.error_count,
        )

    if (
        quality_report.warning_count
        > baseline.quality.maximum_warning_count
    ):
        add_regression(
            difference_id="quality_warning_count_increased",
            message="Quality warning count exceeded the approved maximum.",
            baseline_value=baseline.quality.maximum_warning_count,
            current_value=quality_report.warning_count,
        )
    elif (
        quality_report.warning_count
        < baseline.quality.maximum_warning_count
    ):
        add_improvement(
            difference_id="quality_warning_count_decreased",
            message="Quality warning count decreased.",
            baseline_value=baseline.quality.maximum_warning_count,
            current_value=quality_report.warning_count,
        )

    baseline_warning_ids = set(
        baseline.quality.allowed_warning_check_ids
    )

    current_warning_ids = set(
        _warning_check_ids(quality_report)
    )

    new_warning_ids = sorted(
        current_warning_ids - baseline_warning_ids
    )

    removed_warning_ids = sorted(
        baseline_warning_ids - current_warning_ids
    )

    for warning_id in new_warning_ids:
        add_regression(
            difference_id=f"new_warning_{warning_id}",
            message=(
                "A new quality warning appeared that was not approved "
                "in the baseline."
            ),
            current_value=warning_id,
        )

    for warning_id in removed_warning_ids:
        add_improvement(
            difference_id=f"removed_warning_{warning_id}",
            message="An approved warning is no longer present.",
            baseline_value=warning_id,
        )

    passed = not regressions

    if passed and not review_changes:
        summary = (
            "The current Phase 7 result matches the approved semantic "
            "baseline with no review-only changes."
        )
    elif passed:
        summary = (
            "No blocking semantic regressions were detected, but one or more "
            "text-value, citation, topic-resolution, or retrieval changes "
            "require manual review."
        )
    else:
        summary = (
            "The current Phase 7 result contains blocking regressions "
            "relative to the approved baseline."
        )

    return Phase7RegressionReport(
        case_id=baseline.case_id,
        passed=passed,
        regression_count=len(regressions),
        review_change_count=len(review_changes),
        improvement_count=len(improvements),
        regressions=regressions,
        review_changes=review_changes,
        improvements=improvements,
        summary=summary,
    )
