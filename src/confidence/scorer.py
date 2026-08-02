from __future__ import annotations

from collections.abc import Mapping, Sequence
import warnings

from src.confidence.components import COMPONENT_SCORERS
from src.confidence.config import (
    DEFAULT_CONFIDENCE_WEIGHTS,
    confidence_level_from_score,
    validate_confidence_weights,
)
from src.confidence.models import (
    CONFIDENCE_DISPLAY_LABELS,
    ConfidenceComponentCode,
    ConfidenceComponentStatus,
    ConfidenceResult,
    ConfidenceScoringContext,
    ConfidenceScoringConfig,
    ConfidenceProfile,
)
from src.validation import (
    ReportMode,
    ValidatedReportPayload,
    ValidationCode,
    ValidationResult,
    ValidationSeverity,
    build_assertion_id,
)
from src.schemas.regulatory_assertion import RegulatoryAssertion
from src.validation.conflicts import NormalizationError, normalize_regulatory_value
from src.validation.evidence import canonicalize_evidence_target_field


STRENGTHS = {
    ConfidenceComponentCode.PARCEL_MATCH: "Parcel identity was verified.",
    ConfidenceComponentCode.ZONING_MATCH: "The applicable zoning framework was identified.",
    ConfidenceComponentCode.PRIMARY_OFFICIAL_DOCUMENT: "A controlling official regulatory document was verified.",
    ConfidenceComponentCode.HEIGHT_RULE_SUPPORTED: "The principal height rule was supported by official evidence.",
    ConfidenceComponentCode.COVERAGE_RULE_SUPPORTED: "The principal coverage rule was supported by official evidence.",
    ConfidenceComponentCode.USE_RULE_SUPPORTED: "An applicable use rule was supported by official evidence.",
    ConfidenceComponentCode.PARKING_RULE_SUPPORTED: "A parking requirement or official exemption was verified.",
    ConfidenceComponentCode.NO_UNRESOLVED_SOURCE_CONFLICTS: "No unresolved source conflicts were identified after adequate comparison.",
}

LIMITATIONS = {
    ConfidenceComponentCode.PARCEL_MATCH: "Parcel identity was not fully verified.",
    ConfidenceComponentCode.ZONING_MATCH: "The applicable zoning framework was not fully verified.",
    ConfidenceComponentCode.PRIMARY_OFFICIAL_DOCUMENT: "A controlling official regulatory document or its regulatory date was not fully verified.",
    ConfidenceComponentCode.HEIGHT_RULE_SUPPORTED: "A controlling height rule was not fully verified.",
    ConfidenceComponentCode.COVERAGE_RULE_SUPPORTED: "A controlling coverage rule was not fully verified.",
    ConfidenceComponentCode.USE_RULE_SUPPORTED: "A use-specific rule was not fully verified.",
    ConfidenceComponentCode.PARKING_RULE_SUPPORTED: "A parking requirement or exemption was not verified.",
    ConfidenceComponentCode.NO_UNRESOLVED_SOURCE_CONFLICTS: "Source comparison was incomplete or an unresolved conflict remains.",
}

LOW_CAP_SCORE = 69
MEDIUM_CAP_SCORE = 89
USE_FIELDS = frozenset({"permitted_uses", "prohibited_uses", "conditional_uses", "use_category", "use_restrictions"})
PARKING_FIELDS = frozenset({"parking_rules", "parking_requirement", "parking_requirements", "parking_exemption"})


def _cap_reasons(
    validation: ValidationResult,
    payload: ValidatedReportPayload,
    *,
    config: ConfidenceScoringConfig,
    use_satisfied: bool,
    parking_satisfied: bool,
) -> tuple[list[str], int | None]:
    codes = {issue.code for issue in validation.issues}
    reasons: list[str] = []
    if not validation.report_generation_allowed:
        reasons.append("Phase 11 contains blocking validation failures.")
    if payload.report_mode is ReportMode.VALIDATION_ONLY:
        reasons.append("The validated report payload is validation-only.")
    specific = (
        (ValidationCode.PARCEL_NOT_FOUND, "The parcel was not found."),
        (ValidationCode.ZONING_NOT_IDENTIFIED, "The applicable zoning framework was not identified."),
        (ValidationCode.PRIMARY_DOCUMENT_MISSING, "The primary official regulatory document was not identified."),
    )
    reasons.extend(message for code, message in specific if code in codes)
    critical_conflict = bool(validation.conflict_fields) or bool(
        codes & {ValidationCode.SOURCE_CONFLICT, ValidationCode.MAX_STORIES_CONFLICT, ValidationCode.COVERAGE_CONFLICT}
    )
    if critical_conflict:
        reasons.append("A critical regulatory source conflict remains unresolved.")
    critical_evidence = any(
        issue.severity in {ValidationSeverity.ERROR, ValidationSeverity.CRITICAL}
        and issue.code in {
            ValidationCode.MAX_STORIES_EVIDENCE_MISSING,
            ValidationCode.COVERAGE_EVIDENCE_MISSING,
            ValidationCode.SOURCE_ASSERTIONS_INCOMPLETE,
        }
        for issue in validation.issues
    )
    if critical_evidence:
        reasons.append("Critical regulatory evidence or source-assertion coverage is incomplete.")
    low_cap = bool(reasons)
    use_conflict = bool(set(validation.conflict_fields) & USE_FIELDS)
    if config.profile is ConfidenceProfile.FULL_ZONING_FEASIBILITY:
        if use_conflict:
            reasons.append("An applicable use-rule conflict remains unresolved.")
            low_cap = True
        elif not use_satisfied:
            reasons.append("Full zoning feasibility confidence cannot be High because the applicable use rule was not verified.")
    if config.parking_is_critical and not parking_satisfied:
        reasons.append("A project-critical parking rule was not verified.")
        low_cap = True
    reasons = list(dict.fromkeys(reasons))
    if low_cap:
        return reasons, LOW_CAP_SCORE
    if config.profile is ConfidenceProfile.FULL_ZONING_FEASIBILITY and not use_satisfied:
        return reasons, MEDIUM_CAP_SCORE
    return reasons, None


def _eligible_assertions(
    validation: ValidationResult,
    external: Sequence[RegulatoryAssertion] | None,
) -> tuple[list, int]:
    verified_by_id = {item.assertion_id: item for item in validation.verified_assertions}
    if external is None:
        return list(validation.verified_assertions), 0
    ignored = 0
    matched_ids: set[str] = set()
    for assertion in external:
        field_name = canonicalize_evidence_target_field(assertion.field_name)
        raw_value = assertion.canonical_value
        if raw_value is None:
            raw_value = assertion.raw_value if assertion.raw_value is not None else assertion.value
        try:
            canonical_value = normalize_regulatory_value(field_name, raw_value)
            assertion_id = build_assertion_id(
                field_name=field_name,
                canonical_value=canonical_value,
                source_document_id=assertion.source_document_id,
                source_section_id=assertion.source_section_id,
                page_number=assertion.page_number,
                regulatory_scope=assertion.regulatory_scope,
                standard_kind=assertion.standard_kind,
            )
        except (NormalizationError, TypeError, ValueError):
            ignored += 1
            continue
        if assertion_id not in verified_by_id or assertion_id not in validation.verified_assertion_ids:
            ignored += 1
        else:
            matched_ids.add(assertion_id)
    return [item for item in validation.verified_assertions if item.assertion_id in matched_ids], ignored


def _required_conflict_fields(
    validation: ValidationResult,
    assertions: Sequence,
    config: ConfidenceScoringConfig,
    height_fields: frozenset[str],
) -> frozenset[str]:
    required = set(height_fields) | {"max_lot_coverage_pct"}
    available = set(validation.assertion_coverage_by_field) | {item.field_name for item in assertions}
    if config.profile is ConfidenceProfile.FULL_ZONING_FEASIBILITY or available & USE_FIELDS:
        required.update(USE_FIELDS & available or {"permitted_uses"})
    if available & PARKING_FIELDS:
        required.update(PARKING_FIELDS & available)
    elif config.parking_is_critical:
        required.add("parking_rules")
    return frozenset(required)


def score_analysis_confidence(
    validation_result: ValidationResult,
    validated_payload: ValidatedReportPayload,
    *,
    regulatory_assertions: Sequence[RegulatoryAssertion] | None = None,
    confidence_profile: ConfidenceProfile = ConfidenceProfile.DEVELOPMENT_ENVELOPE,
    config: ConfidenceScoringConfig | None = None,
    weights: Mapping[ConfidenceComponentCode, int] | None = None,
) -> ConfidenceResult:
    """Score only Phase 11 verified state using fixed, deterministic binary rules.

    Deprecated:
        ``regulatory_assertions`` is retained only for legacy adapters. New code
        must rely on ``validation_result.verified_assertions``. The parameter will
        be removed in a future major version.
    """
    # Compatibility input remains fail-closed and is never used as an
    # authority source.  It is intentionally silent so production/test Phase
    # 16 routes emit no project-originated deprecation warnings.
    configured = validate_confidence_weights(weights or DEFAULT_CONFIDENCE_WEIGHTS)
    scoring_config = config or ConfidenceScoringConfig(profile=confidence_profile)
    eligible_assertions, ignored_count = _eligible_assertions(validation_result, regulatory_assertions)
    configured_height = scoring_config.required_height_fields
    height_fields = frozenset(
        configured_height
        if configured_height is not None
        else validation_result.controlling_rule_fields.get("height", [])
    )
    conflict_fields = _required_conflict_fields(
        validation_result,
        eligible_assertions,
        scoring_config,
        height_fields,
    )
    context = ConfidenceScoringContext(
        validation_result=validation_result.model_copy(deep=True),
        validated_payload=validated_payload.model_copy(deep=True),
        verified_assertions=[item.model_copy(deep=True) for item in eligible_assertions],
        required_height_fields=height_fields,
        required_conflict_fields=conflict_fields,
        ignored_external_assertion_count=ignored_count,
    )
    components = [
        COMPONENT_SCORERS[code](context, configured[code])
        for code in ConfidenceComponentCode
    ]
    raw_score = sum(component.points_awarded for component in components)
    by_code = {item.code: item for item in components}
    caps, cap_score = _cap_reasons(
        context.validation_result,
        context.validated_payload,
        config=scoring_config,
        use_satisfied=bool(by_code[ConfidenceComponentCode.USE_RULE_SUPPORTED].points_awarded),
        parking_satisfied=bool(by_code[ConfidenceComponentCode.PARKING_RULE_SUPPORTED].points_awarded),
    )
    internal_score = min(raw_score, cap_score) if cap_score is not None else raw_score
    level = confidence_level_from_score(internal_score)
    return ConfidenceResult(
        raw_score=raw_score,
        internal_score=internal_score,
        level=level,
        profile=scoring_config.profile,
        display_label=CONFIDENCE_DISPLAY_LABELS[level],
        components=components,
        strengths=[STRENGTHS[item.code] for item in components if item.status is ConfidenceComponentStatus.SATISFIED],
        limitations=(
            [LIMITATIONS[item.code] for item in components if item.status is not ConfidenceComponentStatus.SATISFIED]
            + (["One or more external assertions were ignored because Phase 11 did not verify their provenance."] if ignored_count else [])
        ),
        applied_caps=caps,
        report_generation_allowed=context.validation_result.report_generation_allowed,
    )
