from __future__ import annotations

import json
import math
from collections.abc import Collection
from pathlib import Path
from typing import Any

from src.agent.schemas import FeasibilityAnalysisResult
from src.validation.dependencies import resolve_verified_derived_fields
from src.validation.assertions import (
    ASSERTION_COVERAGE_INCOMPLETE,
    validate_regulatory_assertions,
)
from src.validation.evidence import (
    as_mapping,
    canonicalize_evidence_target_field,
    collect_regulatory_assertions,
)
from src.validation.models import (
    AnalysisInput,
    RegulatoryDocumentContext,
    ValidationContext,
    ValidationIssue,
    ValidationCheck,
    ValidationCode,
    ValidationResult,
    ValidationSeverity,
    ValidationStatus,
)
from src.validation.rules import (
    DEFAULT_CRITICAL_RULE_FIELDS,
    validate_calculation_reproducibility,
    validate_coverage_evidence,
    validate_critical_rules,
    validate_document_effective_date,
    validate_lot_area,
    validate_max_stories_evidence,
    validate_parcel_found,
    validate_primary_document,
    validate_source_conflicts,
    validate_zoning_identified,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = PROJECT_ROOT / "data" / "zoning_registry.json"


def _registry_documents() -> dict[str, Any]:
    try:
        with REGISTRY_PATH.open("r", encoding="utf-8") as file:
            payload = json.load(file)
    except (OSError, json.JSONDecodeError):
        return {}
    documents = payload.get("documents", {}) if isinstance(payload, dict) else {}
    return documents if isinstance(documents, dict) else {}


def _adapt_documents(value: Any) -> list[RegulatoryDocumentContext]:
    container = as_mapping(value)
    raw_documents = container.get("documents", value if isinstance(value, list) else [])
    if not isinstance(raw_documents, list):
        return []
    registry = _registry_documents()
    adapted: list[RegulatoryDocumentContext] = []
    for raw in raw_documents:
        item = as_mapping(raw)
        document_id = str(item.get("document_id") or "").strip()
        metadata = registry.get(document_id, {})
        if not isinstance(metadata, dict):
            metadata = {}
        legal_status = item.get("legal_status") or metadata.get("legal_status")
        source_role = item.get("source_role")
        adapted.append(
            RegulatoryDocumentContext(
                document_id=document_id,
                title=str(item.get("title") or metadata.get("document_title") or ""),
                document_type=item.get("document_type") or metadata.get("document_type"),
                source_role=source_role,
                official=(
                    metadata.get("source_type", "official") == "official"
                    and legal_status not in {"unofficial", "rejected"}
                ),
                registry_source=item.get("registry_source") or str(REGISTRY_PATH),
                document_url=metadata.get("document_url"),
                local_artifact_path=item.get("local_artifact_path") or metadata.get("local_path"),
                effective_date=item.get("effective_date") or metadata.get("effective_date"),
                adoption_date=item.get("adoption_date") or metadata.get("adoption_date"),
                ordinance_adoption_date=item.get("ordinance_adoption_date") or metadata.get("ordinance_adoption_date"),
                amendment_effective_date=item.get("amendment_effective_date") or metadata.get("amendment_effective_date"),
                version_date=item.get("version_date") or metadata.get("version_date"),
                current_as_of_date=item.get("current_as_of_date") or metadata.get("current_as_of_date"),
                version_label=metadata.get("version_label"),
                status=item.get("status") or metadata.get("status"),
                legal_status=legal_status,
                supersedes=list(metadata.get("supersedes") or []),
                superseded_by=list(metadata.get("superseded_by") or []),
                currency=item.get("currency") or metadata.get("currency"),
                section_currency=dict(metadata.get("section_currency") or {}),
            )
        )
    return adapted


def adapt_validation_context(analysis_result: AnalysisInput) -> ValidationContext:
    """Adapt the current Phase 10 result or a legacy mapping without mutation."""
    if isinstance(analysis_result, ValidationContext):
        return analysis_result.model_copy(deep=True)
    if isinstance(analysis_result, FeasibilityAnalysisResult):
        return ValidationContext(
            property_record=analysis_result.property_record,
            zoning_record=analysis_result.zoning_context,
            zoning_rules=analysis_result.zoning_rules,
            regulatory_documents=_adapt_documents(analysis_result.regulatory_documents),
            calculation_result=analysis_result.zoning_calculation,
            unit_estimate=analysis_result.unit_capacity,
            regulatory_assertions=analysis_result.regulatory_assertions,
        )
    mapping = as_mapping(analysis_result)
    return ValidationContext(
        property_record=mapping.get("property_record") or mapping.get("property_summary"),
        zoning_record=(
            mapping.get("zoning_context")
            or mapping.get("zoning_record")
            or mapping.get("zoning_summary")
        ),
        zoning_rules=mapping.get("zoning_rules") or mapping.get("development_rules"),
        regulatory_documents=_adapt_documents(mapping.get("regulatory_documents", [])),
        calculation_result=(
            mapping.get("zoning_calculation") or mapping.get("calculation_result")
        ),
        unit_estimate=mapping.get("unit_capacity") or mapping.get("unit_estimate"),
        regulatory_assertions=(
            mapping.get("regulatory_assertions")
            or mapping.get("per_source_assertions")
            or mapping.get("source_assertions")
            or []
        ),
    )


def _unit_reproducibility_check(context: ValidationContext) -> tuple[ValidationCheck, set[str]]:
    container = as_mapping(context.unit_estimate)
    estimate = as_mapping(container.get("estimate")) or container
    if not estimate:
        return ValidationCheck(
            name="unit_calculation_reproducible", passed=True, blocking=False
        ), set()
    required = {
        "preliminary_gross_envelope_sq_ft",
        "planning_efficiency_pct",
        "average_unit_size_sq_ft",
        "raw_estimated_unit_capacity",
        "preliminary_unit_planning_estimate",
        "formula",
    }
    missing = sorted(field for field in required if estimate.get(field) in (None, ""))
    issues: list[ValidationIssue] = []
    if missing:
        issues.append(
            ValidationIssue(
                code=ValidationCode.CALCULATION_NOT_REPRODUCIBLE,
                severity=ValidationSeverity.ERROR,
                field_name="unit_capacity_calculation",
                message=f"Unit-capacity calculation fields are missing: {missing}.",
                remediation="Persist all Phase 9 inputs, formula, raw capacity, and rounded output.",
                metadata={"missing_fields": missing},
            )
        )
    else:
        try:
            raw_expected = (
                float(estimate["preliminary_gross_envelope_sq_ft"])
                * float(estimate["planning_efficiency_pct"])
                / 100
                / float(estimate["average_unit_size_sq_ft"])
            )
            if not math.isclose(
                float(estimate["raw_estimated_unit_capacity"]),
                raw_expected,
                rel_tol=1e-6,
                abs_tol=0.01,
            ):
                raise ValueError("raw estimated unit capacity does not match recorded inputs")
        except (TypeError, ValueError, ZeroDivisionError) as exc:
            issues.append(
                ValidationIssue(
                    code=ValidationCode.CALCULATION_OUTPUT_MISMATCH,
                    severity=ValidationSeverity.CRITICAL,
                    field_name="unit_capacity_calculation",
                    message=f"Unit-capacity calculation is not reproducible: {exc}.",
                    remediation="Re-run the deterministic Phase 9 calculation.",
                )
            )
    return ValidationCheck(
        name="unit_calculation_reproducible",
        passed=not issues,
        blocking=bool(issues),
        issues=issues,
    ), ({
        "planning_efficiency_pct",
        "average_unit_size_sq_ft",
    } if not issues else set())


def _derived_candidates(context: ValidationContext) -> set[str]:
    calculation = as_mapping(context.calculation_result)
    envelope = as_mapping(calculation.get("envelope")) or calculation
    unit_container = as_mapping(context.unit_estimate)
    estimate = as_mapping(unit_container.get("estimate")) or unit_container
    values = {
        "coverage_limited_footprint_sq_ft": envelope.get("coverage_limited_footprint_sq_ft"),
        "preliminary_gross_envelope_sq_ft": envelope.get("preliminary_gross_envelope_sq_ft"),
        "raw_estimated_unit_capacity": estimate.get("raw_estimated_unit_capacity"),
        "preliminary_unit_planning_estimate": estimate.get("preliminary_unit_planning_estimate"),
    }
    return {field for field, value in values.items() if value is not None}


def _controlling_height_fields(
    context: ValidationContext,
    configured_critical: set[str],
) -> list[str]:
    calculation = as_mapping(context.calculation_result)
    envelope = as_mapping(calculation.get("envelope")) or calculation
    fields = {
        field
        for field in {"max_stories", "max_height_ft"}
        if field in configured_critical
    }
    if envelope.get("applied_max_stories") is not None:
        fields.add("max_stories")
    if envelope.get("applied_max_height_ft") is not None:
        fields.add("max_height_ft")
    return sorted(fields)


def _deduplicate_issues(issues: list[ValidationIssue]) -> list[ValidationIssue]:
    unique: list[ValidationIssue] = []
    seen: set[tuple[Any, ...]] = set()
    for issue in issues:
        key = (
            issue.code,
            issue.field_name,
            tuple(issue.source_document_ids),
            tuple(issue.source_section_ids),
        )
        if key not in seen:
            seen.add(key)
            unique.append(issue)
    return unique


def validate_zoning_analysis(
    analysis_result: AnalysisInput,
    *,
    critical_rule_fields: Collection[str] | None = None,
) -> ValidationResult:
    """Run the deterministic Phase 11 checks and aggregate a stable result."""
    context = adapt_validation_context(analysis_result)
    context.regulatory_assertions = collect_regulatory_assertions(context)
    parcel_check = validate_parcel_found(context)
    lot_check = validate_lot_area(context)
    zoning_check = validate_zoning_identified(context)
    primary_document_check = validate_primary_document(context)
    effective_date_check = validate_document_effective_date(context)
    stories_check = validate_max_stories_evidence(context)
    coverage_check = validate_coverage_evidence(context)
    calculation_check = validate_calculation_reproducibility(context)
    unit_check, unit_input_fields = _unit_reproducibility_check(context)
    conflict_check = validate_source_conflicts(context)
    checks = [
        parcel_check,
        lot_check,
        zoning_check,
        primary_document_check,
        effective_date_check,
        stories_check,
        coverage_check,
        calculation_check,
        unit_check,
        conflict_check,
    ]

    verified_fields: set[str] = set()
    if parcel_check.passed:
        verified_fields.add("parcel")
    if lot_check.passed:
        verified_fields.add("lot_area_sqft")
    if zoning_check.passed:
        verified_fields.add("zoning")
    if primary_document_check.passed:
        verified_fields.add("primary_regulatory_document")
    if effective_date_check.passed:
        verified_fields.add("document_effective_date")
    if stories_check.passed:
        verified_fields.add("max_stories")
    if coverage_check.passed:
        verified_fields.add("max_lot_coverage_pct")
    if calculation_check.passed:
        verified_fields.add("zoning_calculation")
    verified_fields.update(unit_input_fields)

    conflicts = {
        issue.field_name
        for issue in conflict_check.issues
        if issue.field_name
        and issue.severity in {ValidationSeverity.ERROR, ValidationSeverity.CRITICAL}
    }
    verified_fields.difference_update(conflicts)
    configured_critical = set(critical_rule_fields or DEFAULT_CRITICAL_RULE_FIELDS)
    critical_check = validate_critical_rules(
        context,
        critical_rule_fields=configured_critical,
        verified_fields=verified_fields,
    )
    checks.append(critical_check)

    pre_assertion_issues = _deduplicate_issues(
        [issue for check in checks for issue in check.issues]
    )
    verified_assertions, assertion_coverage = validate_regulatory_assertions(
        context,
        conflict_fields=conflicts,
        blocking_issues=pre_assertion_issues,
        required_fields=configured_critical,
        verified_fields=verified_fields,
    )
    assertion_fields = {assertion.field_name for assertion in verified_assertions}
    rule_values = as_mapping(context.zoning_rules)
    incomplete_assertion_issues = [
        ValidationIssue(
            code=ValidationCode.SOURCE_ASSERTIONS_INCOMPLETE,
            severity=ValidationSeverity.CRITICAL,
            field_name=field_name,
            message=(
                f"Critical field {field_name!r} has no preserved per-source regulatory assertion."
            ),
            remediation="Preserve a field-targeted value and source reference before conflict validation.",
        )
        for field_name in sorted(configured_critical)
        if rule_values.get(field_name) not in (None, "", [])
        and field_name not in assertion_fields
    ]
    assertion_check = ValidationCheck(
        name="per_source_assertions_complete",
        passed=not incomplete_assertion_issues,
        blocking=bool(incomplete_assertion_issues),
        issues=incomplete_assertion_issues,
    )
    checks.append(assertion_check)
    for issue in incomplete_assertion_issues:
        if issue.field_name:
            assertion_coverage[issue.field_name] = ASSERTION_COVERAGE_INCOMPLETE

    preliminary_issues = _deduplicate_issues(
        [issue for check in checks for issue in check.issues]
    )
    preliminary_unverified = {
        issue.field_name
        for issue in preliminary_issues
        if issue.field_name
        and issue.severity in {ValidationSeverity.ERROR, ValidationSeverity.CRITICAL}
    }
    candidates = _derived_candidates(context)
    if not calculation_check.passed:
        candidates.difference_update(
            {
                "coverage_limited_footprint_sq_ft",
                "preliminary_gross_envelope_sq_ft",
            }
        )
    if not unit_check.passed:
        candidates.difference_update(
            {"raw_estimated_unit_capacity", "preliminary_unit_planning_estimate"}
        )
    resolved_derived, dependency_issues = resolve_verified_derived_fields(
        candidate_fields=candidates,
        verified_fields=verified_fields,
        unverified_fields=preliminary_unverified,
        conflict_fields=conflicts,
    )
    verified_fields.update(resolved_derived)
    dependency_check = ValidationCheck(
        name="derived_field_dependencies",
        passed=not dependency_issues,
        blocking=bool(dependency_issues),
        issues=dependency_issues,
    )
    checks.append(dependency_check)

    issues = _deduplicate_issues(
        [issue for check in checks for issue in check.issues]
    )
    blocking = [
        issue
        for issue in issues
        if issue.severity in {ValidationSeverity.ERROR, ValidationSeverity.CRITICAL}
    ]
    warnings = [issue for issue in issues if issue.severity is ValidationSeverity.WARNING]
    status = (
        ValidationStatus.FAILED
        if blocking
        else ValidationStatus.PASSED_WITH_WARNINGS
        if warnings
        else ValidationStatus.PASSED
    )
    unverified = {
        issue.field_name
        for issue in issues
        if issue.field_name
        and issue.severity in {ValidationSeverity.ERROR, ValidationSeverity.CRITICAL}
    }
    missing_critical = {
        field_name
        for field_name in configured_critical
        if field_name not in verified_fields
    }
    return ValidationResult(
        status=status,
        report_generation_allowed=not blocking,
        checks=checks,
        issues=issues,
        blocking_issue_count=len(blocking),
        warning_count=len(warnings),
        verified_fields=sorted(verified_fields),
        unverified_fields=sorted(unverified),
        missing_critical_fields=sorted(missing_critical),
        conflict_fields=sorted(conflicts),
        verified_assertions=verified_assertions,
        verified_assertion_ids=[item.assertion_id for item in verified_assertions],
        assertion_coverage_by_field=assertion_coverage,
        controlling_rule_fields={
            "height": _controlling_height_fields(context, configured_critical),
            "coverage": ["max_lot_coverage_pct"]
            if "max_lot_coverage_pct" in configured_critical
            else [],
        },
    )
