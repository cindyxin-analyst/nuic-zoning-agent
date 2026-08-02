from __future__ import annotations

from typing import Any

from src.validation.evidence import as_mapping
from src.validation.models import (
    AnalysisInput,
    ReportMode,
    ValidatedReportPayload,
    ValidationIssue,
    ValidationResult,
)
from src.validation.validator import adapt_validation_context


MAX_STORIES_FALLBACK = (
    "Maximum story count could not be verified from the retrieved official materials."
)
COVERAGE_FALLBACK = (
    "Maximum building coverage could not be verified from the retrieved official materials."
)
FOOTPRINT_FALLBACK = (
    "Maximum buildable footprint could not be verified because one or more required zoning inputs were not verified."
)
GROSS_ENVELOPE_FALLBACK = (
    "Gross buildable area could not be verified because one or more required zoning inputs were not verified."
)
UNIT_ESTIMATE_FALLBACK = (
    "Estimated unit capacity could not be verified because one or more required zoning or calculation inputs were not verified."
)


class ReportGenerationBlockedError(RuntimeError):
    """Raised when a factual development report is requested after failed validation."""


def ensure_report_generation_allowed(validation_result: ValidationResult) -> None:
    """Prevent factual report generation when Phase 11 has blocking issues."""
    if not validation_result.report_generation_allowed:
        codes = ", ".join(issue.code.value for issue in validation_result.issues)
        raise ReportGenerationBlockedError(
            "Factual report generation is blocked by Phase 11 validation. "
            f"Issues: {codes or 'unknown validation failure'}."
        )


def _story_value(context: Any) -> Any:
    rules = as_mapping(context.zoning_rules)
    if rules.get("max_stories") is not None:
        return rules["max_stories"]
    calculation = as_mapping(context.calculation_result)
    return as_mapping(calculation.get("story_limit")).get("max_stories")


def build_validated_report_payload(
    analysis_result: AnalysisInput,
    validation_result: ValidationResult,
) -> ValidatedReportPayload:
    """Copy only verified facts into the Phase 12-safe report boundary."""
    context = adapt_validation_context(analysis_result)
    rules = as_mapping(context.zoning_rules)
    verified = set(validation_result.verified_fields)
    facts: dict[str, Any] = {}
    if "parcel" in verified:
        parcel = as_mapping(context.property_record)
        facts["property"] = {
            key: parcel.get(key)
            for key in (
                "normalized_address",
                "latitude",
                "longitude",
                "block",
                "lot",
                "source_name",
            )
            if parcel.get(key) is not None
        }
        if "lot_area_sqft" in verified:
            facts["property"]["lot_area_sqft"] = parcel.get("lot_area_sqft")
    if "zoning" in verified:
        facts["zoning"] = as_mapping(context.zoning_record)
    if "primary_regulatory_document" in verified:
        facts["regulatory_documents"] = [
            document.model_dump(mode="json") for document in context.regulatory_documents
        ]
    if "max_stories" in verified and "max_stories" not in validation_result.conflict_fields:
        facts["max_stories"] = _story_value(context)
    if (
        "max_lot_coverage_pct" in verified
        and "max_lot_coverage_pct" not in validation_result.conflict_fields
    ):
        facts["max_lot_coverage_pct"] = rules.get("max_lot_coverage_pct")
    calculation = as_mapping(context.calculation_result)
    envelope = as_mapping(calculation.get("envelope")) or calculation
    unit_container = as_mapping(context.unit_estimate)
    estimate = as_mapping(unit_container.get("estimate")) or unit_container
    derived_values = {
        "coverage_limited_footprint_sq_ft": envelope.get("coverage_limited_footprint_sq_ft"),
        "preliminary_gross_envelope_sq_ft": envelope.get("preliminary_gross_envelope_sq_ft"),
        "raw_estimated_unit_capacity": estimate.get("raw_estimated_unit_capacity"),
        "preliminary_unit_planning_estimate": estimate.get("preliminary_unit_planning_estimate"),
    }
    for field_name, value in derived_values.items():
        if field_name in verified and field_name not in validation_result.conflict_fields:
            facts[field_name] = value

    fallback_messages: dict[str, str] = {}
    if "max_stories" not in facts:
        fallback_messages["max_stories"] = MAX_STORIES_FALLBACK
    if "max_lot_coverage_pct" not in facts:
        fallback_messages["max_lot_coverage_pct"] = COVERAGE_FALLBACK
    if "coverage_limited_footprint_sq_ft" not in facts:
        fallback_messages["coverage_limited_footprint_sq_ft"] = FOOTPRINT_FALLBACK
    if "preliminary_gross_envelope_sq_ft" not in facts:
        fallback_messages["preliminary_gross_envelope_sq_ft"] = GROSS_ENVELOPE_FALLBACK
    if context.unit_estimate is not None and "preliminary_unit_planning_estimate" not in facts:
        fallback_messages["preliminary_unit_planning_estimate"] = UNIT_ESTIMATE_FALLBACK

    safe_issues = [_safe_issue(issue) for issue in validation_result.issues]
    derived_unverified = {
        field_name
        for field_name, value in derived_values.items()
        if value is not None and field_name not in facts
    }
    return ValidatedReportPayload(
        report_generation_allowed=validation_result.report_generation_allowed,
        report_mode=(
            ReportMode.FACTUAL
            if validation_result.report_generation_allowed
            else ReportMode.VALIDATION_ONLY
        ),
        verified_facts=facts,
        unverified_fields=sorted(
            set(validation_result.unverified_fields) | derived_unverified
        ),
        conflict_fields=validation_result.conflict_fields,
        fallback_messages=fallback_messages,
        validation_issues=safe_issues,
    )


def _safe_issue(issue: ValidationIssue) -> ValidationIssue:
    """Remove raw numeric conclusions from the Phase 12-facing issue metadata."""
    safe_keys = {
        "reason",
        "expected_field",
        "actual_fields",
        "document_id",
        "dependency",
        "missing_inputs",
        "missing_fields",
    }
    return issue.model_copy(
        update={
            "metadata": {
                key: value for key, value in issue.metadata.items() if key in safe_keys
            }
        },
        deep=True,
    )
