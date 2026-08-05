from __future__ import annotations

from decimal import Decimal
from typing import Any

from src.calculations.development_scenario_calculator import calculate_development_scenario
from src.schemas.development_scenario import (
    DensityLimitInput,
    DevelopmentScenarioAssumptions,
    DevelopmentScenarioInputs,
    DevelopmentScenarioParcelInputs,
    DevelopmentScenarioResult,
    DevelopmentScenarioRuleInputs,
    OpenSpaceRequirementInput,
    ParkingRatioInput,
    ScenarioEvidenceReference,
    ScenarioInputOrigin,
    ScenarioInputStatus,
    ScenarioNumericInput,
    ScenarioTextInput,
    SetbackInputs,
)
from src.schemas.property import PropertyRecord
from src.validation.models import ValidatedRegulatoryAssertion


class DevelopmentScenarioInputError(ValueError):
    pass


def calculate_option_scenario(
    *,
    verified_parcel_facts: DevelopmentScenarioParcelInputs,
    verified_regulatory_rules: DevelopmentScenarioRuleInputs,
    assumptions: DevelopmentScenarioAssumptions,
) -> DevelopmentScenarioResult:
    """Stable Phase 20 boundary; performs deterministic local calculation only."""
    return calculate_development_scenario(
        DevelopmentScenarioInputs(
            parcel=verified_parcel_facts,
            rules=verified_regulatory_rules,
            assumptions=assumptions,
        )
    )


REGULATORY_FIELD_ALIASES: dict[str, frozenset[str]] = {
    "max_lot_coverage_pct": frozenset({"max_lot_coverage_pct", "maximum_lot_coverage", "maximum_building_coverage"}),
    "max_stories": frozenset({"max_stories", "maximum_stories", "story_limit", "selected_max_stories", "maximum_building_stories"}),
    "max_height_ft": frozenset({"max_height_ft", "maximum_height_ft", "maximum_height", "max_height", "building_height_ft"}),
    "far": frozenset({"far", "floor_area_ratio", "maximum_far", "max_far"}),
    "minimum_lot_area_sqft": frozenset({"minimum_lot_area_sqft", "minimum_lot_area", "min_lot_area_sqft", "min_lot_area_sq_ft"}),
    "minimum_lot_width_ft": frozenset({"minimum_lot_width_ft", "minimum_lot_width", "min_lot_width_ft"}),
    "minimum_lot_depth_ft": frozenset({"minimum_lot_depth_ft", "minimum_lot_depth", "min_lot_depth_ft"}),
    "density_limit": frozenset({"density_limit", "density_units_per_acre", "residential_density"}),
    "parking_ratio": frozenset({"parking_ratio", "parking_rules"}),
    "open_space_requirement": frozenset({"open_space_requirement", "open_space_pct"}),
    "building_type": frozenset({"building_type", "building_form"}),
    "max_building_depth_ft": frozenset({
        "max_building_depth_ft", "maximum_building_depth_ft",
        "maximum_building_depth", "building_depth",
    }),
}

FINDING_CATEGORY_TO_CANONICAL = {
    "maximum_lot_coverage": "max_lot_coverage_pct",
    "maximum_stories": "max_stories",
    "maximum_height": "max_height_ft",
    "floor_area_ratio": "far",
    "minimum_lot_area": "minimum_lot_area_sqft",
    "minimum_lot_width": "minimum_lot_width_ft",
    "minimum_lot_depth": "minimum_lot_depth_ft",
    "density": "density_limit",
    "building_type": "building_type",
    "maximum_building_depth": "max_building_depth_ft",
}


def _field_matches(field: str, canonical: str) -> bool:
    return field in REGULATORY_FIELD_ALIASES.get(canonical, frozenset({canonical}))


def _missing(*, origin=ScenarioInputOrigin.REGULATORY_RULE, status=ScenarioInputStatus.NOT_FOUND_IN_APPLICABLE_SOURCES, note=None):
    return ScenarioNumericInput(status=status, origin=origin, note=note)


def _parcel(value: Any, units: str, *, verified: bool, note: str, metadata=None) -> ScenarioNumericInput:
    if value is None or not verified:
        return _missing(origin=ScenarioInputOrigin.PARCEL_FACT, status=ScenarioInputStatus.REQUIRES_REVIEW, note=note)
    source_name = str((metadata or {}).get("source_name") or "verified_parcel_source")
    return ScenarioNumericInput(
        value=Decimal(str(value)),
        units=units,
        status=ScenarioInputStatus.VERIFIED,
        origin=ScenarioInputOrigin.PARCEL_FACT,
        note=note,
        metadata=metadata or {},
        source_refs=[
            ScenarioEvidenceReference(
                document_id=f"parcel:{source_name}",
                source_index=source_name,
            )
        ],
    )


def _assertion_input(assertions: list[ValidatedRegulatoryAssertion], field: str, units: str | None, allowed: frozenset[str]) -> ScenarioNumericInput:
    matches = [item for item in assertions if _field_matches(item.field_name, field)]
    if not matches:
        return _missing()
    if any(item.source_document_id not in allowed for item in matches):
        raise DevelopmentScenarioInputError(f"{field} uses an out-of-scope regulatory document")
    values = {str(item.canonical_value) for item in matches}
    if len(values) != 1:
        return _missing(status=ScenarioInputStatus.CONFLICT, note=f"Conflicting verified assertions for {field}")
    item = matches[0]
    ref = ScenarioEvidenceReference(document_id=item.source_document_id, section_id=item.source_section_id, page_number=item.page_number, source_index=item.assertion_id)
    return ScenarioNumericInput(value=Decimal(str(item.canonical_value)), units=units, status=ScenarioInputStatus.VERIFIED, origin=ScenarioInputOrigin.REGULATORY_RULE, source_refs=[ref])


def _basis(assertions, field, allowed, allowed_bases):
    matches = [item for item in assertions if _field_matches(item.field_name, field)]
    if not matches:
        return None, "unknown", ScenarioInputStatus.NOT_FOUND_IN_APPLICABLE_SOURCES, []
    if any(item.source_document_id not in allowed for item in matches):
        raise DevelopmentScenarioInputError(f"{field} uses an out-of-scope document")
    item = matches[0]
    inferred_basis = (
        "units_per_acre" if item.field_name == "density_units_per_acre"
        else "percent_of_lot" if item.field_name == "open_space_pct"
        else "unknown"
    )
    basis = str((item.metadata or {}).get("basis") or inferred_basis)
    refs = [ScenarioEvidenceReference(document_id=item.source_document_id, section_id=item.source_section_id, page_number=item.page_number, source_index=item.assertion_id)]
    if basis not in allowed_bases:
        return None, "unknown", ScenarioInputStatus.REQUIRES_REVIEW, refs
    return Decimal(str(item.canonical_value)), basis, ScenarioInputStatus.VERIFIED, refs


def _finding_refs(finding, analysis, allowed: frozenset[str]) -> list[ScenarioEvidenceReference]:
    sources = {item.source_id: item for item in analysis.sources if item.source_id}
    refs = []
    for source_id in finding.source_ids:
        source = sources.get(source_id)
        if source is None or not source.document_id:
            raise DevelopmentScenarioInputError(
                f"Verified finding {finding.category} has no current source-graph node"
            )
        if source.document_id not in allowed:
            raise DevelopmentScenarioInputError(
                f"{finding.category} uses an out-of-scope regulatory document"
            )
        refs.append(ScenarioEvidenceReference(
            document_id=source.document_id,
            section_id=source.section,
            page_number=source.page,
            source_index=source.source_id,
        ))
    return refs


def build_verified_regulatory_input_catalog(
    *,
    development_analysis,
    validation_result,
    applicable_document_ids,
) -> DevelopmentScenarioRuleInputs:
    """Unify final verified findings and assertions under canonical scenario keys."""
    allowed = frozenset(applicable_document_ids)
    assertions = list(validation_result.verified_assertions)
    density_rate, density_basis, density_status, density_refs = _basis(
        assertions, "density_limit", allowed,
        {"units_per_acre","units_per_1000_sqft","absolute_units","lot_area_per_unit_sqft"},
    )
    parking_rate, parking_basis, parking_status, parking_refs = _basis(
        assertions, "parking_ratio", allowed,
        {"spaces_per_unit","spaces_per_1000_residential_sqft","spaces_per_1000_nonresidential_sqft","absolute_spaces"},
    )
    open_rate, open_basis, open_status, open_refs = _basis(
        assertions, "open_space_requirement", allowed,
        {"percent_of_lot","percent_of_gross_floor_area","sqft_per_unit","absolute_sqft"},
    )
    rules = DevelopmentScenarioRuleInputs(
        minimum_lot_area_sqft=_assertion_input(assertions, "minimum_lot_area_sqft", "sqft", allowed),
        minimum_lot_width_ft=_assertion_input(assertions, "minimum_lot_width_ft", "ft", allowed),
        minimum_lot_depth_ft=_assertion_input(assertions, "minimum_lot_depth_ft", "ft", allowed),
        max_lot_coverage_pct=_assertion_input(assertions, "max_lot_coverage_pct", "%", allowed),
        max_stories=_assertion_input(assertions, "max_stories", "stories", allowed),
        max_height_ft=_assertion_input(assertions, "max_height_ft", "ft", allowed),
        max_building_depth_ft=_assertion_input(
            assertions, "max_building_depth_ft", "ft", allowed
        ),
        far=_assertion_input(assertions, "far", None, allowed),
        setbacks=SetbackInputs(
            front_ft=_assertion_input(assertions, "min_front_setback_ft", "ft", allowed),
            rear_ft=_assertion_input(assertions, "min_rear_setback_ft", "ft", allowed),
            side_left_ft=_assertion_input(assertions, "min_side_setback_ft", "ft", allowed),
            side_right_ft=_assertion_input(assertions, "min_side_setback_ft", "ft", allowed),
        ),
        density_limit=DensityLimitInput(rate=density_rate, basis=density_basis, status=density_status, source_refs=density_refs),
        parking_ratio=ParkingRatioInput(rate=parking_rate, basis=parking_basis, status=parking_status, source_refs=parking_refs),
        open_space_requirement=OpenSpaceRequirementInput(rate=open_rate, basis=open_basis, status=open_status, source_refs=open_refs),
    )
    updates = {}
    for finding in development_analysis.development_standards:
        canonical = FINDING_CATEGORY_TO_CANONICAL.get(finding.category)
        if canonical is None or not finding.rule_verified:
            continue
        refs = _finding_refs(finding, development_analysis, allowed)
        if finding.display_status == "not_regulated":
            if canonical in {"far", "max_lot_coverage_pct"}:
                current = getattr(rules, canonical)
                if current.status is not ScenarioInputStatus.VERIFIED:
                    updates[canonical] = ScenarioNumericInput(
                        status=ScenarioInputStatus.NOT_SEPARATELY_REGULATED,
                        origin=ScenarioInputOrigin.REGULATORY_RULE,
                        source_refs=refs,
                        note="Not regulated by the verified governing provision.",
                    )
            elif canonical == "density_limit":
                updates["density_limit"] = DensityLimitInput(
                    basis="unknown", status=ScenarioInputStatus.NOT_SEPARATELY_REGULATED,
                    source_refs=refs,
                )
            continue
        if canonical == "building_type":
            updates["building_type"] = ScenarioTextInput(
                value=str(finding.value or finding.finding),
                status=ScenarioInputStatus.VERIFIED,
                source_refs=refs,
                note=finding.finding,
            )
        elif finding.value is not None and canonical not in {"density_limit"}:
            current = getattr(rules, canonical)
            tier_metadata = (
                development_analysis.canonical_standards.selected_height_tier or {}
                if canonical in {"max_stories", "max_height_ft"}
                else {}
            )
            updates[canonical] = ScenarioNumericInput(
                value=Decimal(str(finding.value)),
                units=finding.unit or current.units,
                status=ScenarioInputStatus.VERIFIED,
                origin=ScenarioInputOrigin.REGULATORY_RULE,
                source_refs=refs,
                note=finding.finding,
                metadata=tier_metadata,
            )
    if any(
        item.category == "building_stepbacks"
        for item in development_analysis.development_standards
    ):
        updates["stepback_rules_present"] = True
    return rules.model_copy(update=updates)


def build_development_scenario(
    *,
    property_record: PropertyRecord,
    verified_fields: list[str],
    verified_assertions: list[ValidatedRegulatoryAssertion],
    applicable_document_ids: list[str],
    assumptions: DevelopmentScenarioAssumptions,
    regulatory_catalog: DevelopmentScenarioRuleInputs | None = None,
) -> DevelopmentScenarioResult:
    """Adapt Phase 11 verified inputs into the pure calculator."""
    inputs = build_development_scenario_inputs(
        property_record=property_record,
        verified_fields=verified_fields,
        verified_assertions=verified_assertions,
        applicable_document_ids=applicable_document_ids,
        assumptions=assumptions,
        regulatory_catalog=regulatory_catalog,
    )
    return calculate_development_scenario(inputs)


def build_development_scenario_inputs(
    *,
    property_record: PropertyRecord,
    verified_fields: list[str],
    verified_assertions: list[ValidatedRegulatoryAssertion],
    applicable_document_ids: list[str],
    assumptions: DevelopmentScenarioAssumptions,
    regulatory_catalog: DevelopmentScenarioRuleInputs | None = None,
) -> DevelopmentScenarioInputs:
    """Build the typed, provenance-preserving boundary for the pure calculator."""
    allowed = frozenset(applicable_document_ids)
    density_rate, density_basis, density_status, density_refs = _basis(
        verified_assertions, "density_units_per_acre", allowed,
        {"units_per_acre","units_per_1000_sqft","absolute_units","lot_area_per_unit_sqft"},
    )
    parking_rate, parking_basis, parking_status, parking_refs = _basis(
        verified_assertions, "parking_ratio", allowed,
        {"spaces_per_unit","spaces_per_1000_residential_sqft","spaces_per_1000_nonresidential_sqft","absolute_spaces"},
    )
    open_rate, open_basis, open_status, open_refs = _basis(
        verified_assertions, "open_space_requirement", allowed,
        {"percent_of_lot","percent_of_gross_floor_area","sqft_per_unit","absolute_sqft"},
    )
    dimension_source = (
        property_record.parcel_dimensions.source.value
        if property_record.parcel_dimensions else None
    )
    dimension_verified = dimension_source not in {None, "unresolved"}
    parcel_inputs = DevelopmentScenarioParcelInputs(
            lot_area_sqft=_parcel(property_record.lot_area_sqft, "sqft", verified="lot_area_sqft" in verified_fields, note="Verified parcel lot area", metadata={"source_name": property_record.source_name, "source_timestamp": property_record.source_timestamp, "source_field": "lot_area_sqft"}),
            lot_width_ft=_parcel(property_record.lot_width_ft, "ft", verified="lot_width_ft" in verified_fields or dimension_verified, note="Verified parcel width", metadata={"source_name": dimension_source or property_record.source_name, "source_timestamp": property_record.source_timestamp, "source_field": "lot_width_ft"}),
            lot_depth_ft=_parcel(property_record.lot_depth_ft, "ft", verified="lot_depth_ft" in verified_fields or dimension_verified, note="Verified parcel depth", metadata={"source_name": dimension_source or property_record.source_name, "source_timestamp": property_record.source_timestamp, "source_field": "lot_depth_ft"}),
            parcel_geometry=property_record.parcel_geometry,
            current_building_gfa_sqft=_parcel(
                property_record.current_building_gfa_sqft, "sqft",
                verified=property_record.current_building_gfa_sqft is not None,
                note=("Verified current building GFA" if property_record.current_building_gfa_sqft is not None else "Not available from current official sources"),
                metadata={"source_name": property_record.source_name, "source_timestamp": property_record.source_timestamp, "source_field": "current_building_gfa_sqft"},
            ),
            parcel_shape_status="unknown",
            frontage_count=(
                len(property_record.parcel_dimensions.frontage_lengths_ft)
                if property_record.parcel_dimensions
                and property_record.parcel_dimensions.frontage_lengths_ft
                else None
            ),
            corner_lot_status=(property_record.parcel_dimensions.is_corner_lot if property_record.parcel_dimensions else None),
            through_lot_status=(property_record.parcel_dimensions.is_through_lot if property_record.parcel_dimensions else None),
        )
    rules = regulatory_catalog or DevelopmentScenarioRuleInputs(
            minimum_lot_area_sqft=_assertion_input(verified_assertions, "minimum_lot_area_sqft", "sqft", allowed),
            minimum_lot_width_ft=_assertion_input(verified_assertions, "minimum_lot_width_ft", "ft", allowed),
            minimum_lot_depth_ft=_assertion_input(verified_assertions, "minimum_lot_depth_ft", "ft", allowed),
            max_lot_coverage_pct=_assertion_input(verified_assertions, "max_lot_coverage_pct", "%", allowed),
            max_stories=_assertion_input(verified_assertions, "max_stories", "stories", allowed),
            max_height_ft=_assertion_input(verified_assertions, "max_height_ft", "ft", allowed),
            max_building_depth_ft=_assertion_input(verified_assertions, "max_building_depth_ft", "ft", allowed),
            far=_assertion_input(verified_assertions, "far", None, allowed),
            setbacks=SetbackInputs(
                front_ft=_assertion_input(verified_assertions, "min_front_setback_ft", "ft", allowed),
                rear_ft=_assertion_input(verified_assertions, "min_rear_setback_ft", "ft", allowed),
                side_left_ft=_assertion_input(verified_assertions, "min_side_setback_ft", "ft", allowed),
                side_right_ft=_assertion_input(verified_assertions, "min_side_setback_ft", "ft", allowed),
            ),
            density_limit=DensityLimitInput(rate=density_rate, basis=density_basis, status=density_status, source_refs=density_refs),
            parking_ratio=ParkingRatioInput(rate=parking_rate, basis=parking_basis, status=parking_status, source_refs=parking_refs),
            open_space_requirement=OpenSpaceRequirementInput(rate=open_rate, basis=open_basis, status=open_status, source_refs=open_refs),
        )
    diagnostic_items = {
        "parcel_area_sqft": ("lot_area_sqft", parcel_inputs.lot_area_sqft),
        "lot_width_ft": ("lot_width_ft", parcel_inputs.lot_width_ft),
        "lot_depth_ft": ("lot_depth_ft", parcel_inputs.lot_depth_ft),
        "current_building_gfa_sqft": ("current_building_gfa_sqft", parcel_inputs.current_building_gfa_sqft),
        "max_stories": ("maximum_stories", rules.max_stories),
        "max_height_ft": ("maximum_height_ft", rules.max_height_ft),
        "max_lot_coverage": ("maximum_lot_coverage", rules.max_lot_coverage_pct),
    }
    diagnostics = [{
        "source_field_name": source,
        "normalized_field_name": normalized,
        "value": item.value,
        "verification_status": item.status.value,
    } for normalized, (source, item) in diagnostic_items.items()]
    non_blocking_absence = {
        ScenarioInputStatus.NOT_APPLICABLE,
        ScenarioInputStatus.NOT_SEPARATELY_REGULATED,
    }
    missing = [name for name, (_, item) in diagnostic_items.items() if item.value is None and item.status not in non_blocking_absence]
    lineage = {name: item.source_refs for name, (_, item) in diagnostic_items.items() if item.source_refs}
    return DevelopmentScenarioInputs(
        parcel=parcel_inputs,
        rules=rules,
        assumptions=assumptions,
        field_diagnostics=diagnostics,
        missing_inputs=missing,
        source_lineage=lineage,
    )
