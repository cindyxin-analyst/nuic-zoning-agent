from __future__ import annotations

from collections.abc import Callable

from src.confidence.models import (
    ConfidenceComponentCode,
    ConfidenceComponentResult,
    ConfidenceComponentStatus,
    ConfidenceScoringContext,
)
from src.validation import ValidatedRegulatoryAssertion, ValidationCode, ValidationSeverity


USE_FIELDS = frozenset({"permitted_uses", "prohibited_uses", "conditional_uses", "use_category", "use_restrictions"})
PARKING_FIELDS = frozenset({"parking_rules", "parking_requirement", "parking_requirements", "parking_exemption"})
HEIGHT_FIELDS = frozenset({"max_stories", "max_height_ft", "story_limit_tiers"})
CRITICAL_ASSERTION_FIELDS = frozenset({"max_stories", "max_lot_coverage_pct"})

LABELS = {
    ConfidenceComponentCode.PARCEL_MATCH: "Parcel match",
    ConfidenceComponentCode.ZONING_MATCH: "Zoning match",
    ConfidenceComponentCode.PRIMARY_OFFICIAL_DOCUMENT: "Primary official regulatory document",
    ConfidenceComponentCode.HEIGHT_RULE_SUPPORTED: "Height rule supported",
    ConfidenceComponentCode.COVERAGE_RULE_SUPPORTED: "Coverage rule supported",
    ConfidenceComponentCode.USE_RULE_SUPPORTED: "Use rule supported",
    ConfidenceComponentCode.PARKING_RULE_SUPPORTED: "Parking rule supported",
    ConfidenceComponentCode.NO_UNRESOLVED_SOURCE_CONFLICTS: "No unresolved source conflicts",
}


def _issue_codes(context: ConfidenceScoringContext) -> set[ValidationCode]:
    return {issue.code for issue in context.validation_result.issues}


def _result(code: ConfidenceComponentCode, weight: int, satisfied: bool, explanation: str, *, fields: list[str] | None = None, context: ConfidenceScoringContext, metadata: dict | None = None) -> ConfidenceComponentResult:
    relevant_codes = sorted(
        issue.code.value
        for issue in context.validation_result.issues
        if not fields or issue.field_name in fields
    )
    return ConfidenceComponentResult(
        code=code,
        label=LABELS[code],
        weight=weight,
        points_awarded=weight if satisfied else 0,
        status=ConfidenceComponentStatus.SATISFIED if satisfied else ConfidenceComponentStatus.NOT_SATISFIED,
        explanation=explanation,
        supporting_fields=fields or [],
        validation_codes=relevant_codes,
        metadata={
            **(metadata or {}),
            "unverified_external_assertions_ignored": context.ignored_external_assertion_count,
        },
    )


def _assertions_for(context: ConfidenceScoringContext, fields: frozenset[str]) -> list[ValidatedRegulatoryAssertion]:
    return [
        assertion for assertion in context.verified_assertions
        if assertion.field_name in fields
    ]


def score_parcel_match(context: ConfidenceScoringContext, weight: int) -> ConfidenceComponentResult:
    facts = context.validated_payload.verified_facts.get("property", {})
    identity = bool((facts.get("block") and facts.get("lot")) or facts.get("parcel_id") or facts.get("pams_pin"))
    linked = bool(facts.get("normalized_address") or (facts.get("latitude") is not None and facts.get("longitude") is not None))
    satisfied = "parcel" in context.validation_result.verified_fields and identity and linked and ValidationCode.PARCEL_NOT_FOUND not in _issue_codes(context)
    return _result(ConfidenceComponentCode.PARCEL_MATCH, weight, satisfied, "Parcel identity and its address or spatial linkage were verified." if satisfied else "The parcel could not be reliably matched.", fields=["parcel", "block", "lot"], context=context)


def score_zoning_match(context: ConfidenceScoringContext, weight: int) -> ConfidenceComponentResult:
    satisfied = "zoning" in context.validation_result.verified_fields and "zoning" in context.validated_payload.verified_facts and ValidationCode.ZONING_NOT_IDENTIFIED not in _issue_codes(context)
    return _result(ConfidenceComponentCode.ZONING_MATCH, weight, satisfied, "The applicable zoning framework was identified." if satisfied else "The applicable zoning framework was not fully identified.", fields=["zoning", "zoning_record"], context=context)


def score_primary_official_document(context: ConfidenceScoringContext, weight: int) -> ConfidenceComponentResult:
    verified = set(context.validation_result.verified_fields)
    documents = context.validated_payload.verified_facts.get("regulatory_documents", [])
    blocking_document_issue = any(
        issue.code in {ValidationCode.PRIMARY_DOCUMENT_MISSING, ValidationCode.DOCUMENT_EFFECTIVE_DATE_MISSING}
        and issue.severity in {ValidationSeverity.ERROR, ValidationSeverity.CRITICAL}
        and issue.field_name in {"regulatory_documents", "document_effective_date"}
        for issue in context.validation_result.issues
    )
    satisfied = {"primary_regulatory_document", "document_effective_date"}.issubset(verified) and bool(documents) and not blocking_document_issue
    return _result(ConfidenceComponentCode.PRIMARY_OFFICIAL_DOCUMENT, weight, satisfied, "An official controlling regulatory document and its current version information were verified." if satisfied else "A controlling official document and its regulatory date were not fully verified.", fields=["regulatory_documents", "document_effective_date"], context=context)


def score_height_rule(context: ConfidenceScoringContext, weight: int) -> ConfidenceComponentResult:
    verified = set(context.validation_result.verified_fields)
    blocked = set(context.validation_result.unverified_fields) | set(context.validation_result.missing_critical_fields) | set(context.validation_result.conflict_fields)
    required = set(context.required_height_fields)
    asserted = {item.field_name for item in context.verified_assertions}
    coverage = context.validation_result.assertion_coverage_by_field
    facts = context.validated_payload.verified_facts
    satisfied = bool(required) and all(
        field in verified
        and field in facts
        and field in asserted
        and coverage.get(field) == "complete"
        and field not in blocked
        for field in required
    ) and ValidationCode.MAX_STORIES_EVIDENCE_MISSING not in _issue_codes(context)
    explanation = (
        "All controlling height limits were supported by Phase 11 verified assertions."
        if satisfied
        else "The complete set of controlling height limits could not be determined or fully verified."
    )
    return _result(ConfidenceComponentCode.HEIGHT_RULE_SUPPORTED, weight, satisfied, explanation, fields=sorted(required), context=context)


def score_coverage_rule(context: ConfidenceScoringContext, weight: int) -> ConfidenceComponentResult:
    field = "max_lot_coverage_pct"
    satisfied = field in context.validation_result.verified_fields and field in context.validated_payload.verified_facts and field not in context.validation_result.unverified_fields and field not in context.validation_result.conflict_fields and ValidationCode.COVERAGE_EVIDENCE_MISSING not in _issue_codes(context)
    return _result(ConfidenceComponentCode.COVERAGE_RULE_SUPPORTED, weight, satisfied, "The controlling coverage rule was supported by field-specific official evidence." if satisfied else "The controlling coverage rule was not fully supported by official evidence.", fields=[field], context=context)


def score_use_rule(context: ConfidenceScoringContext, weight: int) -> ConfidenceComponentResult:
    assertions = _assertions_for(context, USE_FIELDS)
    blocked = set(context.validation_result.unverified_fields) | set(context.validation_result.conflict_fields)
    assertion_fields = {item.field_name for item in assertions}
    satisfied = bool(assertions) and not (assertion_fields & blocked)
    return _result(ConfidenceComponentCode.USE_RULE_SUPPORTED, weight, satisfied, "An applicable use rule was preserved with official field-specific evidence." if satisfied else "A use-specific rule was not fully verified.", fields=sorted(assertion_fields or USE_FIELDS), context=context, metadata={"assertion_count": len(assertions)})


def score_parking_rule(context: ConfidenceScoringContext, weight: int) -> ConfidenceComponentResult:
    assertions = _assertions_for(context, PARKING_FIELDS)
    blocked = set(context.validation_result.unverified_fields) | set(context.validation_result.conflict_fields)
    assertion_fields = {item.field_name for item in assertions}
    satisfied = bool(assertions) and not (assertion_fields & blocked)
    return _result(ConfidenceComponentCode.PARKING_RULE_SUPPORTED, weight, satisfied, "An official parking requirement or exemption was verified." if satisfied else "A parking requirement or exemption was not verified.", fields=sorted(assertion_fields or PARKING_FIELDS), context=context, metadata={"assertion_count": len(assertions)})


def score_no_unresolved_conflicts(context: ConfidenceScoringContext, weight: int) -> ConfidenceComponentResult:
    codes = _issue_codes(context)
    conflict_codes = {ValidationCode.SOURCE_CONFLICT, ValidationCode.MAX_STORIES_CONFLICT, ValidationCode.COVERAGE_CONFLICT}
    coverage = context.validation_result.assertion_coverage_by_field
    required = set(context.required_conflict_fields)
    eligible_fields = {item.field_name for item in context.verified_assertions}
    coverage_complete = bool(required) and all(
        coverage.get(field) == "complete" and field in eligible_fields
        for field in required
    )
    scored_conflicts = set(context.validation_result.conflict_fields) & required
    incomplete_issue = any(
        issue.code is ValidationCode.SOURCE_ASSERTIONS_INCOMPLETE
        and issue.field_name in required
        and issue.severity in {ValidationSeverity.ERROR, ValidationSeverity.CRITICAL}
        for issue in context.validation_result.issues
    )
    satisfied = not scored_conflicts and not (codes & conflict_codes) and coverage_complete and not incomplete_issue
    explanation = "No unresolved source conflicts were identified after adequate source comparison." if satisfied else "Source conflicts were unresolved or assertion coverage was insufficient for comparison."
    return _result(ConfidenceComponentCode.NO_UNRESOLVED_SOURCE_CONFLICTS, weight, satisfied, explanation, fields=sorted(required), context=context, metadata={"scored_field_coverage_complete": coverage_complete})


COMPONENT_SCORERS: dict[ConfidenceComponentCode, Callable[[ConfidenceScoringContext, int], ConfidenceComponentResult]] = {
    ConfidenceComponentCode.PARCEL_MATCH: score_parcel_match,
    ConfidenceComponentCode.ZONING_MATCH: score_zoning_match,
    ConfidenceComponentCode.PRIMARY_OFFICIAL_DOCUMENT: score_primary_official_document,
    ConfidenceComponentCode.HEIGHT_RULE_SUPPORTED: score_height_rule,
    ConfidenceComponentCode.COVERAGE_RULE_SUPPORTED: score_coverage_rule,
    ConfidenceComponentCode.USE_RULE_SUPPORTED: score_use_rule,
    ConfidenceComponentCode.PARKING_RULE_SUPPORTED: score_parking_rule,
    ConfidenceComponentCode.NO_UNRESOLVED_SOURCE_CONFLICTS: score_no_unresolved_conflicts,
}
