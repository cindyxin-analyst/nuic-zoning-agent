from __future__ import annotations

import hashlib
import json
from collections.abc import Collection, Sequence
from enum import Enum
from typing import Any

from src.calculations.story_limit import StoryLimitDeterminationError, select_story_limit
from src.validation.conflicts import (
    NormalizationError,
    assertion_list_semantics,
    normalize_regulatory_value,
)
from src.validation.evidence import as_mapping, canonicalize_evidence_target_field
from src.validation.models import (
    ValidatedRegulatoryAssertion,
    ValidationContext,
    ValidationIssue,
    ValidationSeverity,
)
from src.schemas.regulatory_assertion import RegulatoryAssertion
from src.schemas.zoning_rules import ZoningRules


ASSERTION_COVERAGE_COMPLETE = "complete"
ASSERTION_COVERAGE_INCOMPLETE = "incomplete"
ASSERTION_COVERAGE_NOT_AVAILABLE = "not_available"
ASSERTION_COVERAGE_NOT_REQUIRED = "not_required"


def _json_value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_json_value(item) for item in value]
    return value


def build_assertion_id(
    *,
    field_name: str,
    canonical_value: Any,
    source_document_id: str,
    source_section_id: str | None,
    page_number: int | None,
    regulatory_scope: str | None,
    standard_kind: str | None,
) -> str:
    """Build a stable content identifier; this is not an authentication token."""
    payload = {
        "canonical_value": _json_value(canonical_value),
        "field_name": canonicalize_evidence_target_field(field_name),
        "page_number": page_number,
        "regulatory_scope": regulatory_scope,
        "source_document_id": source_document_id,
        "source_section_id": source_section_id,
        "standard_kind": standard_kind,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _current_scopes(context: ValidationContext) -> set[str]:
    zoning = as_mapping(context.zoning_record)
    return {
        str(value).strip().casefold()
        for key in ("base_zone", "redevelopment_plan", "subdistrict")
        if (value := zoning.get(key)) not in (None, "")
    }


def _story_tier_dependency_is_verified(
    assertion: RegulatoryAssertion,
    context: ValidationContext,
    verified_fields: Collection[str],
) -> bool:
    basis = assertion.metadata.get("story_tier_selection_basis")
    if not isinstance(basis, dict):
        return True
    if basis.get("selection_type") != "story_tier":
        return False
    dependencies = basis.get("site_fact_dependencies")
    values = basis.get("site_fact_values")
    units = basis.get("site_fact_units")
    if dependencies != ["lot_area_sq_ft"] or not isinstance(values, dict) or not isinstance(units, dict):
        return False
    if (
        "parcel" not in verified_fields
        or "lot_area_sqft" not in verified_fields
        or units.get("lot_area_sq_ft") != "sq_ft"
    ):
        return False
    parcel = as_mapping(context.property_record)
    if not str(parcel.get("source_name") or "").strip():
        return False
    parcel_area = parcel.get("lot_area_sqft")
    if values.get("lot_area_sq_ft") != parcel_area:
        return False
    if context.zoning_rules is None:
        return False
    try:
        rules = (
            context.zoning_rules
            if isinstance(context.zoning_rules, ZoningRules)
            else ZoningRules.model_validate(context.zoning_rules)
        )
        selection = select_story_limit(parcel_area, rules)
    except (StoryLimitDeterminationError, TypeError, ValueError):
        return False
    index = selection.matched_tier_index
    raw_value = assertion.raw_value if assertion.raw_value is not None else assertion.value
    return (
        selection.status.value == basis.get("calculation_status") == "calculated"
        and index == basis.get("selected_tier_index")
        and basis.get("selected_tier_id") == f"tier_{index}"
        and basis.get("selection_basis") == "lot_area_range"
        and basis.get("source_indexes") == selection.matched_source_section_indexes
        and basis.get("assertion_value_origin") == "story_limit_tier.max_stories"
        and selection.max_stories == raw_value
    )


def validate_regulatory_assertions(
    context: ValidationContext,
    *,
    conflict_fields: Collection[str],
    blocking_issues: Sequence[ValidationIssue],
    required_fields: Collection[str] = (),
    verified_fields: Collection[str] = (),
) -> tuple[list[ValidatedRegulatoryAssertion], dict[str, str]]:
    """Return confidence-eligible assertions and deterministic per-field coverage."""
    documents = {document.document_id: document for document in context.regulatory_documents}
    conflicts = {canonicalize_evidence_target_field(field) for field in conflict_fields}
    blocked = {
        canonicalize_evidence_target_field(issue.field_name)
        for issue in blocking_issues
        if issue.field_name and issue.severity in {ValidationSeverity.ERROR, ValidationSeverity.CRITICAL}
    }
    scopes = _current_scopes(context)
    candidates: dict[str, int] = {}
    verified: list[ValidatedRegulatoryAssertion] = []
    seen: set[str] = set()
    for assertion in context.regulatory_assertions:
        field_name = canonicalize_evidence_target_field(assertion.field_name)
        candidates[field_name] = candidates.get(field_name, 0) + 1
        document = documents.get(assertion.source_document_id)
        locator = assertion.source_section_id or assertion.page_number
        if (
            not field_name
            or document is None
            or not document.official
            or document.status in {"superseded", "inactive"}
            or bool(document.superseded_by)
            or not locator
            or field_name in conflicts
            or field_name in blocked
        ):
            continue
        if assertion.regulatory_scope and scopes and assertion.regulatory_scope.strip().casefold() not in scopes:
            continue
        if field_name == "max_stories" and not _story_tier_dependency_is_verified(
            assertion, context, verified_fields
        ):
            continue
        raw_value = assertion.canonical_value
        if raw_value is None:
            raw_value = assertion.raw_value if assertion.raw_value is not None else assertion.value
        try:
            semantics = assertion_list_semantics(assertion)
            canonical_value = normalize_regulatory_value(
                field_name, raw_value, list_semantics=semantics
            )
        except NormalizationError:
            continue
        assertion_id = build_assertion_id(
            field_name=field_name,
            canonical_value=canonical_value,
            source_document_id=assertion.source_document_id,
            source_section_id=assertion.source_section_id,
            page_number=assertion.page_number,
            regulatory_scope=assertion.regulatory_scope,
            standard_kind=assertion.standard_kind,
        )
        if assertion_id in seen:
            continue
        seen.add(assertion_id)
        verified.append(
            ValidatedRegulatoryAssertion(
                assertion_id=assertion_id,
                field_name=field_name,
                canonical_value=canonical_value,
                list_semantics=semantics,
                source_document_id=assertion.source_document_id,
                source_section_id=assertion.source_section_id,
                page_number=assertion.page_number,
                regulatory_scope=assertion.regulatory_scope,
                standard_kind=assertion.standard_kind,
                metadata={"provenance": "phase11_verified"},
            )
        )
    verified_fields = {item.field_name for item in verified}
    all_fields = set(candidates) | {canonicalize_evidence_target_field(field) for field in required_fields}
    coverage = {
        field: (
            ASSERTION_COVERAGE_COMPLETE
            if field in verified_fields and field not in conflicts
            else ASSERTION_COVERAGE_INCOMPLETE
            if candidates.get(field) or field in required_fields
            else ASSERTION_COVERAGE_NOT_AVAILABLE
        )
        for field in sorted(all_fields)
    }
    return verified, coverage
