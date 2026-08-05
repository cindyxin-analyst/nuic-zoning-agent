from __future__ import annotations

from collections.abc import Iterable

from src.schemas.development_scenario import (
    DevelopmentRisk,
    DevelopmentScenarioInputs,
    DevelopmentScenarioResult,
    RiskAudience,
    ScenarioCalculationStatus,
    ScenarioInputStatus,
)


HUMAN_REVIEW_MESSAGE = (
    "Before acquisition or design decisions, review by a licensed architect, "
    "professional planner, and Jersey City zoning officials is required."
)

COVERAGE_AFFECTED_OUTPUTS = [
    "Coverage-Based Footprint",
    "Estimated Buildable Footprint",
    "Story-Based Gross Floor Area",
    "Estimated Gross Floor Area",
    "Residential Gross Area",
    "Net Residential Area",
    "Estimated Unit Count",
]

_TECHNICAL_MARKERS = (
    "chunk id",
    "chunk_id",
    "source index",
    "source_index",
    "document resolver",
    "document source",
    "retrieval",
    "serialization",
    "schema",
    "formula metadata",
    "calculation method metadata",
    "document_id",
)


def _risk(
    *,
    code: str,
    category: str,
    severity: str,
    title: str,
    message: str,
    resolution: str,
    root_input: str | None = None,
    affected_outputs: Iterable[str] = (),
    audience: RiskAudience = RiskAudience.DECISION_MAKER,
) -> DevelopmentRisk:
    return DevelopmentRisk(
        code=code,
        category=category,
        severity=severity,
        title=title,
        message=message,
        resolution=resolution,
        root_input=root_input,
        affected_outputs=list(dict.fromkeys(affected_outputs)),
        audience=audience,
    )


def classify_technical_diagnostics(
    diagnostics: Iterable[str],
) -> list[DevelopmentRisk]:
    """Keep implementation and evidence-pipeline diagnostics out of public risks."""
    risks: list[DevelopmentRisk] = []
    for index, diagnostic in enumerate(dict.fromkeys(str(item) for item in diagnostics if item)):
        if any(marker in diagnostic.casefold() for marker in _TECHNICAL_MARKERS):
            risks.append(
                _risk(
                    code=f"technical_audit_{index}",
                    category="technical_audit",
                    severity="low",
                    title="Internal audit diagnostic",
                    message=diagnostic,
                    resolution="Review the internal evidence and calculation audit logs.",
                    audience=RiskAudience.TECHNICAL_AUDIT,
                )
            )
    return risks


def build_development_risks(
    *,
    inputs: DevelopmentScenarioInputs,
    result: DevelopmentScenarioResult | None,
    geospatial_status: object | None = None,
    technical_diagnostics: Iterable[str] = (),
) -> list[DevelopmentRisk]:
    """Build consolidated risks only from the final canonical scenario state."""
    risks: list[DevelopmentRisk] = []
    technical_diagnostics = tuple(technical_diagnostics)
    parcel, rules = inputs.parcel, inputs.rules

    coverage = rules.max_lot_coverage_pct
    if coverage.status not in {
        ScenarioInputStatus.VERIFIED,
        ScenarioInputStatus.NOT_APPLICABLE,
        ScenarioInputStatus.NOT_SEPARATELY_REGULATED,
    }:
        risks.append(
            _risk(
                code="maximum_lot_coverage_unresolved",
                category="zoning_capacity",
                severity="high",
                title="Maximum lot coverage unresolved",
                message=(
                    "Maximum lot coverage has not been verified. Until coverage or "
                    "another verified footprint control is resolved, the buildable "
                    "footprint, gross floor area, and estimated unit count cannot be confirmed."
                ),
                resolution=(
                    "Confirm whether the governing provision sets a lot-coverage "
                    "percentage or instead controls the envelope through setbacks, "
                    "stepbacks, and building-form standards."
                ),
                root_input="max_lot_coverage_pct",
                affected_outputs=COVERAGE_AFFECTED_OUTPUTS,
            )
        )

    dimensions = []
    if parcel.lot_width_ft.status is not ScenarioInputStatus.VERIFIED:
        dimensions.append("width")
    if parcel.lot_depth_ft.status is not ScenarioInputStatus.VERIFIED:
        dimensions.append("depth")
    if dimensions:
        label = " and ".join(dimensions)
        risks.append(
            _risk(
                code="actual_lot_dimensions_unverified",
                category="parcel_geometry",
                severity="high",
                title=f"Actual lot {label} unverified",
                message=(
                    f"Actual lot {label} remain unverified. A parcel geometry and "
                    "setback review is required before relying on a rectangular envelope."
                ),
                resolution="Obtain verified parcel geometry or official survey dimensions.",
                root_input="lot_width_ft,lot_depth_ft",
                affected_outputs=[
                    "Setback-Based Footprint",
                    "Estimated Buildable Footprint",
                ],
            )
        )

    checks = result.lot_eligibility.checks if result and result.lot_eligibility else {}
    building_form = checks.get("building_form")
    if building_form and building_form.status in {"requires_review", "blocked"}:
        risks.append(
            _risk(
                code="building_form_conditional",
                category="design_review",
                severity="medium",
                title="Building form conditional",
                message=(
                    "Building form depends on the selected height tier, stepback "
                    "table, and Tower-on-a-Base/design provisions."
                ),
                resolution=(
                    "Prepare an architect-led massing test against the applicable "
                    "height tier, building-form, and stepback provisions."
                ),
                root_input="building_type",
                affected_outputs=["Estimated Buildable Footprint", "Estimated Gross Floor Area"],
            )
        )

    for key, title, root_input in (
        ("stories", "Scenario stories exceed the verified maximum", "max_stories"),
        ("height", "Scenario height exceeds the verified maximum", "max_height_ft"),
        ("lot_area", "Lot area does not meet the verified minimum", "lot_area_sqft"),
    ):
        check = checks.get(key)
        if check and check.status == "fail":
            risks.append(
                _risk(
                    code=f"{key}_eligibility_failed",
                    category="zoning_eligibility",
                    severity="high",
                    title=title,
                    message=check.reason or f"The {key} eligibility check failed.",
                    resolution="Revise the scenario and confirm the applicable standard with a planner.",
                    root_input=root_input,
                    affected_outputs=["Estimated Gross Floor Area", "Estimated Unit Count"],
                )
            )

    geo = (
        geospatial_status.model_dump(mode="json")
        if hasattr(geospatial_status, "model_dump")
        else geospatial_status
        if isinstance(geospatial_status, dict)
        else {}
    )
    if geo and (
        geo.get("status") in {"conditional", "review_required", "unresolved"}
        or geo.get("unresolved_dependencies")
    ):
        risks.append(
            _risk(
                code="geospatial_review_required",
                category="geospatial_review",
                severity="medium",
                title="Geometry and geospatial review required",
                message=(
                    "Frontage, parcel shape, Map 3/5, curb/right-of-way, and "
                    "frontage-specific rules may further reduce the development envelope."
                ),
                resolution=(
                    "Complete parcel frontage and shape verification and the applicable "
                    "Map 3/5, curb, right-of-way, and frontage-specific review."
                ),
                root_input="geospatial_verification",
                affected_outputs=["Setback-Based Footprint", "Estimated Buildable Footprint"],
            )
        )

    if any(
        str(item).casefold().startswith("human verification required:")
        for item in technical_diagnostics
    ):
        risks.append(
            _risk(
                code="zoning_context_review_required",
                category="zoning_applicability",
                severity="high",
                title="Zoning context requires human verification",
                message=(
                    "Human verification required for unresolved overlay, historic, "
                    "or regulatory-applicability conditions before relying on the scenario."
                ),
                resolution=(
                    "Confirm the parcel's controlling overlays, historic status, "
                    "and current applicable provisions with Jersey City zoning officials."
                ),
                root_input="zoning_context",
                affected_outputs=[
                    "Estimated Buildable Footprint",
                    "Estimated Gross Floor Area",
                    "Estimated Unit Count",
                ],
            )
        )

    risks.extend(classify_technical_diagnostics(technical_diagnostics))
    deduplicated: dict[tuple[RiskAudience, str], DevelopmentRisk] = {}
    for risk in risks:
        deduplicated.setdefault((risk.audience, risk.code), risk)
    return list(deduplicated.values())


def decision_maker_risks(risks: Iterable[DevelopmentRisk]) -> list[DevelopmentRisk]:
    return [risk for risk in risks if risk.audience is RiskAudience.DECISION_MAKER]


def technical_audit_risks(risks: Iterable[DevelopmentRisk]) -> list[DevelopmentRisk]:
    return [risk for risk in risks if risk.audience is RiskAudience.TECHNICAL_AUDIT]
