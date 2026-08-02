from __future__ import annotations

import math
from datetime import date, datetime
from collections.abc import Collection
from typing import Any

from src.validation.conflicts import detect_source_conflicts, normalize_regulatory_value
from src.validation.evidence import (
    as_mapping,
    field_value,
    has_valid_evidence,
    inspect_evidence_binding,
)
from src.validation.models import (
    RegulatoryDocumentContext,
    ValidationCheck,
    ValidationCode,
    ValidationContext,
    ValidationIssue,
    ValidationSeverity,
)


DEFAULT_CRITICAL_RULE_FIELDS = frozenset({"max_stories", "max_lot_coverage_pct"})


def _issue(
    code: ValidationCode,
    severity: ValidationSeverity,
    message: str,
    *,
    field_name: str | None = None,
    remediation: str | None = None,
    document_ids: list[str] | None = None,
    section_ids: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> ValidationIssue:
    return ValidationIssue(
        code=code,
        severity=severity,
        field_name=field_name,
        message=message,
        remediation=remediation,
        source_document_ids=document_ids or [],
        source_section_ids=section_ids or [],
        metadata=metadata or {},
    )


def _check(name: str, issues: list[ValidationIssue], *, blocking: bool) -> ValidationCheck:
    return ValidationCheck(
        name=name,
        passed=not issues,
        blocking=blocking
        and any(
            issue.severity in {ValidationSeverity.ERROR, ValidationSeverity.CRITICAL}
            for issue in issues
        ),
        issues=issues,
    )


def validate_parcel_found(context: ValidationContext) -> ValidationCheck:
    """Require a parcel record with usable identity or spatial linkage."""
    parcel = as_mapping(context.property_record)
    found = bool(parcel) and bool(
        (parcel.get("block") and parcel.get("lot"))
        or parcel.get("parcel_id")
        or parcel.get("pams_pin")
        or parcel.get("x_uid")
        or parcel.get("parcel_geometry")
        or (parcel.get("latitude") is not None and parcel.get("longitude") is not None)
    )
    issues = [] if found else [
        _issue(
            ValidationCode.PARCEL_NOT_FOUND,
            ValidationSeverity.CRITICAL,
            "No parcel identity or parcel-linked geometry was found.",
            field_name="property_record",
            remediation="Resolve the address to an official parcel before generating a report.",
        )
    ]
    return _check("parcel_found", issues, blocking=True)


def validate_lot_area(context: ValidationContext) -> ValidationCheck:
    """Require a positive square-foot lot area and warn when its source is absent."""
    parcel = as_mapping(context.property_record)
    value = parcel.get("lot_area_sqft")
    issues: list[ValidationIssue] = []
    if value is None:
        issues.append(
            _issue(
                ValidationCode.LOT_AREA_MISSING,
                ValidationSeverity.ERROR,
                "Lot area is unavailable.",
                field_name="lot_area_sqft",
                remediation="Retrieve lot area in square feet from an official parcel source.",
            )
        )
    else:
        try:
            valid = math.isfinite(float(value)) and float(value) > 0
        except (TypeError, ValueError):
            valid = False
        if not valid:
            issues.append(
                _issue(
                    ValidationCode.LOT_AREA_INVALID,
                    ValidationSeverity.ERROR,
                    f"Lot area must be greater than zero square feet; received {value!r}.",
                    field_name="lot_area_sqft",
                    remediation="Correct the parcel source value; do not substitute a default area.",
                )
            )
        elif not str(parcel.get("source_name") or "").strip():
            issues.append(
                _issue(
                    ValidationCode.LOT_AREA_SOURCE_MISSING,
                    ValidationSeverity.WARNING,
                    "Lot area has no traceable parcel source.",
                    field_name="lot_area_sqft",
                    remediation="Attach the official parcel source name to the property record.",
                )
            )
    return _check("lot_area_known", issues, blocking=any(
        issue.severity in {ValidationSeverity.ERROR, ValidationSeverity.CRITICAL}
        for issue in issues
    ))


def validate_zoning_identified(context: ValidationContext) -> ValidationCheck:
    """Require at least one applicable zoning framework identifier."""
    zoning = as_mapping(context.zoning_record)
    identified = any(
        zoning.get(key) not in (None, "", [])
        for key in (
            "base_zone",
            "redevelopment_plan",
            "subdistrict",
            "overlay_zones",
            "historic_district",
        )
    )
    redevelopment_unresolved = (
        not zoning.get("redevelopment_plan")
        and any(
            "replan=yes" in str(warning).casefold().replace(" ", "")
            for warning in zoning.get("warnings", [])
        )
    )
    if redevelopment_unresolved:
        identified = False
    issues = [] if identified else [
        _issue(
            ValidationCode.ZONING_NOT_IDENTIFIED,
            ValidationSeverity.CRITICAL,
            (
                "The GIS context indicates a redevelopment plan applies, but the plan was not resolved."
                if redevelopment_unresolved
                else "No base zone, redevelopment plan, subdistrict, overlay, or historic district was identified."
            ),
            field_name="zoning_record",
            remediation="Resolve the parcel against the official zoning layers.",
        )
    ]
    return _check("zoning_identified", issues, blocking=True)


def primary_documents(context: ValidationContext) -> list[RegulatoryDocumentContext]:
    return [
        document
        for document in context.regulatory_documents
        if document.source_role == "primary"
        and document.official
        and document.document_id.strip()
        and document.title.strip()
        and document.document_type
        and (
            document.registry_source
            or document.document_url
            or document.local_artifact_path
        )
    ]


def validate_primary_document(context: ValidationContext) -> ValidationCheck:
    """Require a stable, official primary regulatory document reference."""
    documents = primary_documents(context)
    issues = [] if documents else [
        _issue(
            ValidationCode.PRIMARY_DOCUMENT_MISSING,
            ValidationSeverity.CRITICAL,
            "No complete official primary regulatory document was identified.",
            field_name="regulatory_documents",
            remediation="Resolve the controlling ordinance or redevelopment plan through the document registry.",
        )
    ]
    return _check("primary_document_identified", issues, blocking=True)


def validate_document_effective_date(context: ValidationContext) -> ValidationCheck:
    """Require legal/version metadata for each controlling primary document."""
    documents = primary_documents(context)
    effective_fields = {
        document.document_id: (_effective_date_field(document) or _currency_field(document))
        for document in documents
    }
    missing = [document for document in documents if not effective_fields[document.document_id]]
    issues = [
        _issue(
            ValidationCode.DOCUMENT_EFFECTIVE_DATE_MISSING,
            ValidationSeverity.ERROR,
            f"The effective/adoption/version status is not established for primary document {document.document_id!r}.",
            field_name="document_effective_date",
            remediation="Verify an adoption/effective date or an explicit current adopted version in the registry.",
            document_ids=[document.document_id],
        )
        for document in missing
    ]
    secondary_missing = [
        document
        for document in context.regulatory_documents
        if document.source_role != "primary"
        and not _effective_date_field(document)
    ]
    issues.extend(
        _issue(
            ValidationCode.DOCUMENT_EFFECTIVE_DATE_MISSING,
            ValidationSeverity.WARNING,
            f"Supporting document {document.document_id!r} has no verified effective/version date.",
            field_name="supporting_document_effective_date",
            remediation="Verify the supporting document date before relying on it independently.",
            document_ids=[document.document_id],
        )
        for document in secondary_missing
    )
    check = _check("document_effective_date_known", issues, blocking=True)
    check.metadata["accepted_date_fields"] = {
        document_id: field_name
        for document_id, field_name in effective_fields.items()
        if field_name
    }
    return check


def _currency_field(document: RegulatoryDocumentContext) -> str | None:
    """Accept an explicit, validated official currency snapshot instead of a fake date."""
    from src.regulatory_currency import current_rule_eligible
    try:
        eligible, status = current_rule_eligible(document.currency)
    except (TypeError, ValueError):
        return None
    return f"currency:{status}" if eligible else None


def _effective_date_field(document: RegulatoryDocumentContext) -> str | None:
    """Return the explicit legal/current-version date field that parses successfully."""
    for field_name in (
        "effective_date",
        "adoption_date",
        "ordinance_adoption_date",
        "amendment_effective_date",
        "version_date",
        "current_as_of_date",
    ):
        value = getattr(document, field_name, None)
        if value in (None, ""):
            continue
        try:
            date.fromisoformat(str(value))
        except ValueError:
            try:
                datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            except ValueError:
                continue
        return field_name
    return None


def _story_value(context: ValidationContext) -> Any:
    value = field_value(context.zoning_rules, "max_stories")
    if value is not None:
        return value
    calculation = as_mapping(context.calculation_result)
    story_limit = as_mapping(calculation.get("story_limit"))
    return story_limit.get("max_stories")


def _story_evidence_field(context: ValidationContext) -> str:
    if field_value(context.zoning_rules, "max_stories") is not None:
        return "max_stories"
    return "story_limit_tiers"


def validate_max_stories_evidence(context: ValidationContext) -> ValidationCheck:
    """Reject a story conclusion unless an official locatable source supports it."""
    value = _story_value(context)
    issues: list[ValidationIssue] = []
    if value is None:
        issues.append(
            _issue(
                ValidationCode.MAX_STORIES_MISSING,
                ValidationSeverity.ERROR,
                "Maximum story count is missing.",
                field_name="max_stories",
                remediation="Extract the applicable story limit from official materials.",
            )
        )
    elif not has_valid_evidence(
        context.zoning_rules,
        field_name=_story_evidence_field(context),
        known_documents=context.regulatory_documents,
    ):
        issues.extend(_evidence_binding_issues(context, _story_evidence_field(context)))
        issues.append(
            _issue(
                ValidationCode.MAX_STORIES_EVIDENCE_MISSING,
                ValidationSeverity.CRITICAL,
                "Maximum story count has a value but lacks traceable official evidence.",
                field_name="max_stories",
                remediation="Attach a known official document and page, section, chunk, or exact quote.",
                metadata={"unverified_value": value},
            )
        )
    return _check("max_stories_supported", issues, blocking=True)


def validate_coverage_evidence(context: ValidationContext) -> ValidationCheck:
    """Reject a coverage conclusion unless an official locatable source supports it."""
    value = field_value(context.zoning_rules, "max_lot_coverage_pct")
    issues: list[ValidationIssue] = []
    if value is None:
        issues.append(
            _issue(
                ValidationCode.COVERAGE_MISSING,
                ValidationSeverity.ERROR,
                "Maximum building/lot coverage is missing.",
                field_name="max_lot_coverage_pct",
                remediation="Extract the applicable coverage standard from official materials.",
            )
        )
    elif not has_valid_evidence(
        context.zoning_rules,
        field_name="max_lot_coverage_pct",
        known_documents=context.regulatory_documents,
    ):
        issues.extend(_evidence_binding_issues(context, "max_lot_coverage_pct"))
        issues.append(
            _issue(
                ValidationCode.COVERAGE_EVIDENCE_MISSING,
                ValidationSeverity.CRITICAL,
                "Maximum building/lot coverage has a value but lacks traceable official evidence.",
                field_name="max_lot_coverage_pct",
                remediation="Attach a known official document and page, section, chunk, or exact quote.",
                metadata={"unverified_value": value},
            )
        )
    return _check("coverage_supported", issues, blocking=True)


def _evidence_binding_issues(
    context: ValidationContext,
    field_name: str,
) -> list[ValidationIssue]:
    outcomes = inspect_evidence_binding(
        context.zoning_rules,
        field_name=field_name,
        known_documents=context.regulatory_documents,
    )
    if any(item["reason"] == "valid" for item in outcomes):
        return []
    reason_codes = {
        "target_missing": ValidationCode.EVIDENCE_TARGET_MISSING,
        "target_mismatch": ValidationCode.EVIDENCE_TARGET_MISMATCH,
        "document_unknown": ValidationCode.EVIDENCE_DOCUMENT_UNKNOWN,
        "document_unofficial": ValidationCode.EVIDENCE_DOCUMENT_UNOFFICIAL,
        "document_superseded": ValidationCode.EVIDENCE_DOCUMENT_SUPERSEDED,
        "locator_missing": ValidationCode.EVIDENCE_LOCATOR_MISSING,
    }
    issues: list[ValidationIssue] = []
    seen: set[str] = set()
    for outcome in outcomes:
        reason = outcome["reason"]
        if reason in seen or reason not in reason_codes:
            continue
        seen.add(reason)
        issues.append(
            _issue(
                reason_codes[reason],
                ValidationSeverity.ERROR,
                f"Evidence for {field_name!r} is invalid: {reason}.",
                field_name=field_name,
                remediation="Bind the field to a current official document with a non-empty locator.",
                document_ids=(
                    [outcome["document_id"]] if outcome.get("document_id") else []
                ),
                metadata=outcome,
            )
        )
    return issues


def _calculation_parts(context: ValidationContext) -> dict[str, Any]:
    calculation = as_mapping(context.calculation_result)
    envelope = as_mapping(calculation.get("envelope"))
    source = envelope or calculation
    coverage = source.get("max_lot_coverage_pct")
    if coverage is None and source.get("coverage_fraction") is not None:
        coverage = source["coverage_fraction"]
    return {
        "lot_area": source.get("lot_area_sq_ft", calculation.get("lot_area_sq_ft")),
        "coverage": coverage,
        "stories": source.get("applied_max_stories"),
        "footprint": source.get(
            "coverage_limited_footprint_sq_ft",
            source.get("reported_footprint_sqft", source.get("max_buildable_footprint_sqft")),
        ),
        "gross": source.get("preliminary_gross_envelope_sq_ft"),
        "formula": source.get("formula"),
    }


def validate_calculation_reproducibility(context: ValidationContext) -> ValidationCheck:
    """Recompute footprint and gross envelope from stored inputs and formula metadata."""
    parts = _calculation_parts(context)
    issues: list[ValidationIssue] = []
    missing_inputs = [name for name in ("lot_area", "coverage") if parts[name] is None]
    if missing_inputs:
        issues.append(
            _issue(
                ValidationCode.CALCULATION_INPUT_MISSING,
                ValidationSeverity.ERROR,
                f"Calculation inputs are missing: {missing_inputs}.",
                field_name="zoning_calculation",
                remediation="Persist lot area and coverage with the calculation result.",
                metadata={"missing_inputs": missing_inputs},
            )
        )
    if not str(parts["formula"] or "").strip():
        issues.append(
            _issue(
                ValidationCode.CALCULATION_FORMULA_MISSING,
                ValidationSeverity.ERROR,
                "Calculation formula/method metadata is missing.",
                field_name="zoning_calculation",
                remediation="Persist the deterministic formula used by the calculation engine.",
            )
        )
    if parts["footprint"] is None:
        issues.append(
            _issue(
                ValidationCode.CALCULATION_NOT_REPRODUCIBLE,
                ValidationSeverity.ERROR,
                "The reported footprint output is missing.",
                field_name="coverage_limited_footprint_sq_ft",
                remediation="Persist the calculation output together with its inputs and formula.",
            )
        )
    if not issues:
        try:
            coverage_pct = normalize_regulatory_value(
                "max_lot_coverage_pct", parts["coverage"]
            )
            expected_footprint = float(parts["lot_area"]) * float(coverage_pct) / 100
            if not math.isclose(
                float(parts["footprint"]), expected_footprint, rel_tol=1e-6, abs_tol=0.01
            ):
                issues.append(
                    _issue(
                        ValidationCode.CALCULATION_OUTPUT_MISMATCH,
                        ValidationSeverity.CRITICAL,
                        "Reported footprint does not match lot area × coverage.",
                        field_name="coverage_limited_footprint_sq_ft",
                        remediation="Re-run the deterministic calculation with the recorded inputs.",
                        metadata={
                            "reported": parts["footprint"],
                            "expected": expected_footprint,
                        },
                    )
                )
            if parts["gross"] is not None and parts["stories"] is not None:
                expected_gross = expected_footprint * int(parts["stories"])
                if not math.isclose(
                    float(parts["gross"]), expected_gross, rel_tol=1e-6, abs_tol=0.01
                ):
                    issues.append(
                        _issue(
                            ValidationCode.CALCULATION_OUTPUT_MISMATCH,
                            ValidationSeverity.CRITICAL,
                            "Reported gross envelope does not match footprint × stories.",
                            field_name="preliminary_gross_envelope_sq_ft",
                            remediation="Re-run the deterministic calculation with the recorded inputs.",
                            metadata={"reported": parts["gross"], "expected": expected_gross},
                        )
                    )
        except (TypeError, ValueError) as exc:
            issues.append(
                _issue(
                    ValidationCode.CALCULATION_NOT_REPRODUCIBLE,
                    ValidationSeverity.ERROR,
                    f"Calculation values could not be normalized: {exc}",
                    field_name="zoning_calculation",
                    remediation="Store numeric calculation inputs with explicit units.",
                )
            )
    return _check("calculations_reproducible", issues, blocking=True)


def validate_source_conflicts(context: ValidationContext) -> ValidationCheck:
    """Detect unresolved official assertions after explicit precedence and normalization."""
    conflicts, failures = detect_source_conflicts(context.regulatory_assertions)
    issues: list[ValidationIssue] = []
    for field_name, assertions in conflicts.items():
        code = {
            "max_stories": ValidationCode.MAX_STORIES_CONFLICT,
            "max_lot_coverage_pct": ValidationCode.COVERAGE_CONFLICT,
            "max_building_coverage_percent": ValidationCode.COVERAGE_CONFLICT,
        }.get(field_name, ValidationCode.SOURCE_CONFLICT)
        issues.append(
            _issue(
                code,
                ValidationSeverity.CRITICAL,
                f"Official sources contain unresolved conflicting values for {field_name}.",
                field_name=field_name,
                remediation="Resolve applicability or explicit supersession before reporting a value.",
                document_ids=sorted({item.source_document_id for item in assertions}),
                section_ids=sorted({item.source_section_id for item in assertions if item.source_section_id}),
                metadata={"values": [item.value for item in assertions]},
            )
        )
    for failure in failures:
        issues.append(
            _issue(
                ValidationCode.NORMALIZATION_FAILED,
                ValidationSeverity.ERROR,
                failure["error"],
                field_name=failure["field_name"],
                remediation="Correct the value or provide explicit unit metadata.",
                document_ids=[failure["source_document_id"]],
            )
        )
    return _check("source_conflicts", issues, blocking=True)


def validate_critical_rules(
    context: ValidationContext,
    *,
    critical_rule_fields: Collection[str],
    verified_fields: Collection[str],
) -> ValidationCheck:
    """Require configured rules to exist and have already passed evidence validation."""
    issues: list[ValidationIssue] = []
    specialized = {"max_stories", "max_lot_coverage_pct"}
    for field_name in sorted(set(critical_rule_fields)):
        value = _story_value(context) if field_name == "max_stories" else field_value(
            context.zoning_rules, field_name
        )
        if (value in (None, "", [])) or field_name not in verified_fields:
            if field_name not in specialized:
                issues.append(
                    _issue(
                        ValidationCode.CRITICAL_RULE_MISSING,
                        ValidationSeverity.ERROR,
                        f"Critical zoning rule {field_name!r} is missing or unverified.",
                        field_name=field_name,
                        remediation="Retrieve an official source and attach valid evidence for this rule.",
                    )
                )
    return _check("critical_rules_complete", issues, blocking=True)
