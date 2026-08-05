from decimal import Decimal
from pathlib import Path

from src.schemas.development_scenario import (
    DevelopmentScenarioAssumptions,
    ScenarioCalculationStatus,
    ScenarioInputOrigin,
    ScenarioInputStatus,
    ScenarioNumericInput,
)
from src.schemas.property import PropertyRecord
from src.services.development_analysis_service import build_development_analysis
from src.tiered_development_standards import extract_density_control_rule
from tests.phase16_helpers import assertion, rdp_resolution, rdp_zoning, validation
from tests.tiered_height_helpers import tables


def _tier_assertion():
    standard, transit = tables()
    return assertion(
        "tiered_building_height",
        {
            "standard_table": standard.model_dump(mode="json"),
            "transit_table": transit.model_dump(mode="json"),
        },
        "jackson_hill_rdp",
        "Density and Height Requirements",
        14,
        metadata={
            "within_hblr_1000_ft": False,
            "table_number": "1.1 / 1.2",
            "normalized_table_excerpt": standard.tiers[2].normalized_table_excerpt,
            "supports": ["maximum_stories", "maximum_height"],
        },
    )


def _density_assertion():
    rule = extract_density_control_rule(
        "Density is not regulated by floor area ratio or units per acre in this zone. "
        'Instead, a "building envelope" is defined depending on site size and shape.',
        source_id="density",
        zone_name="Zone 1",
    )
    return assertion(
        "density_control_method",
        rule.model_dump(mode="json"),
        "jackson_hill_rdp",
        "Density and Height Requirements",
        14,
        metadata={"supports": ["density", "floor_area_ratio"]},
    )


def _assumption(value, units):
    return ScenarioNumericInput(
        value=Decimal(str(value)),
        units=units,
        status=ScenarioInputStatus.USER_ASSUMPTION,
        origin=ScenarioInputOrigin.USER_ASSUMPTION,
    )


def _build(*, coverage=False, with_assumptions=False):
    assertions = [
        _tier_assertion(),
        _density_assertion(),
        assertion("min_lot_area_sq_ft", 2500.0, "jackson_hill_rdp", "Lot Requirements", 13),
        assertion("min_lot_width_ft", 25.0, "jackson_hill_rdp", "Lot Requirements", 13),
        assertion("min_lot_depth_ft", 100.0, "jackson_hill_rdp", "Lot Requirements", 13),
        assertion(
            "building_type",
            "Building form is conditional on the selected height tier, stepback table, and Tower-on-a-Base/design provisions.",
            "jackson_hill_rdp",
            "Design Requirements",
            15,
        ),
    ]
    if coverage:
        assertions.append(assertion(
            "max_lot_coverage_pct", 60, "jackson_hill_rdp", "Coverage", 14
        ))
    assumptions = (
        DevelopmentScenarioAssumptions(
            planning_efficiency_pct=_assumption(80, "%"),
            average_unit_size_sqft=_assumption(750, "sqft/unit"),
            ground_floor_nonresidential_sqft=_assumption(0, "sqft"),
        )
        if with_assumptions else None
    )
    return build_development_analysis(
        address="Stable Phase 19.1 fixture",
        property_record=PropertyRecord(
            normalized_address="Stable Phase 19.1 fixture, Jersey City, NJ",
            lot_area_sqft=17952.84,
            lot_width_ft=None,
            lot_depth_ft=None,
            source_name="Official parcel fixture",
        ),
        zoning_record=rdp_zoning(),
        applicable_documents=rdp_resolution(),
        validation_result=validation(*assertions),
        scenario_assumptions=assumptions,
    )


def test_max_stories_propagates_from_key_standards_to_scenario():
    analysis = _build()
    finding = next(x for x in analysis.development_standards if x.category == "maximum_stories")
    assert finding.value == analysis.scenario_inputs.rules.max_stories.value == Decimal("6")


def test_max_height_propagates_from_key_standards_to_scenario():
    analysis = _build()
    finding = next(x for x in analysis.development_standards if x.category == "maximum_height")
    assert finding.value == analysis.scenario_inputs.rules.max_height_ft.value == Decimal("65.0")


def test_tier_selected_stories_propagate_with_sources():
    analysis = _build()
    rule = analysis.scenario_inputs.rules.max_stories
    assert rule.source_refs and rule.source_refs[0].document_id == "jackson_hill_rdp"
    assert rule.source_refs[0].page_number == 14
    assert rule.metadata["selected_tier"]["maximum_stories"] == 6


def test_tier_selected_height_propagates_with_sources():
    analysis = _build()
    rule = analysis.scenario_inputs.rules.max_height_ft
    assert rule.source_refs and rule.source_refs[0].document_id == "jackson_hill_rdp"
    assert rule.source_refs[0].section_id == "Density and Height Requirements"
    assert rule.metadata["selection_basis"]


def test_minimum_lot_area_propagates_as_regulatory_rule():
    scenario = _build().scenario_inputs
    assert scenario.parcel.lot_area_sqft.value == Decimal("17952.84")
    assert scenario.rules.minimum_lot_area_sqft.value == Decimal("2500.0")


def test_minimum_lot_width_is_not_used_as_actual_lot_width():
    scenario = _build().scenario_inputs
    assert scenario.rules.minimum_lot_width_ft.value == Decimal("25.0")
    assert scenario.parcel.lot_width_ft.value is None


def test_minimum_lot_depth_is_not_used_as_actual_lot_depth():
    scenario = _build().scenario_inputs
    assert scenario.rules.minimum_lot_depth_ft.value == Decimal("100.0")
    assert scenario.parcel.lot_depth_ft.value is None


def test_actual_lot_width_remains_requires_review_when_missing():
    assert _build().scenario_inputs.parcel.lot_width_ft.status is ScenarioInputStatus.REQUIRES_REVIEW


def test_actual_lot_depth_remains_requires_review_when_missing():
    assert _build().scenario_inputs.parcel.lot_depth_ft.status is ScenarioInputStatus.REQUIRES_REVIEW


def test_not_regulated_far_is_not_reported_as_not_found():
    assert _build().scenario_inputs.rules.far.status is ScenarioInputStatus.NOT_SEPARATELY_REGULATED


def test_not_regulated_density_is_not_reported_as_not_found():
    assert _build().scenario_inputs.rules.density_limit.status is ScenarioInputStatus.NOT_SEPARATELY_REGULATED


def test_no_far_cap_does_not_block_story_based_gfa():
    scenario = _build(coverage=True, with_assumptions=True).development_scenario
    assert scenario.calculations["far_gfa_cap"].status is ScenarioCalculationStatus.NOT_APPLICABLE
    assert scenario.calculations["story_gfa"].status is ScenarioCalculationStatus.CALCULATED
    assert scenario.calculations["gross_floor_area"].status is ScenarioCalculationStatus.CALCULATED


def test_building_type_condition_propagates_to_scenario_constraints():
    analysis = _build(with_assumptions=True)
    assert analysis.scenario_inputs.rules.building_type.status is ScenarioInputStatus.VERIFIED
    assert "selected height tier" in analysis.development_scenario.constraints["building_type"]


def test_key_standards_and_scenario_inputs_share_canonical_values():
    analysis = _build()
    standards = {item.category: item for item in analysis.development_standards}
    assert standards["maximum_stories"].value == analysis.scenario_inputs.rules.max_stories.value
    assert standards["maximum_height"].value == analysis.scenario_inputs.rules.max_height_ft.value
    assert analysis.regulatory_input_consistency_status == "consistent"
    assert analysis.regulatory_fields_missing_after_propagation == []


def test_scenario_template_is_built_after_verified_findings():
    analysis = _build()
    assert "max_stories" in analysis.regulatory_fields_propagated
    assert analysis.scenario_inputs.rules.max_stories.note.startswith("6 stories")


def test_streamlit_does_not_render_verified_story_as_not_found():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    assert '"Maximum stories": template.rules.max_stories' in source
    assert "Verified Regulatory Standards" in source


def test_streamlit_separates_actual_lot_dimensions_from_minimum_requirements():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    assert "Verified Parcel Facts" in source
    assert '"Minimum lot width": template.rules.minimum_lot_width_ft' in source
    assert '"Minimum lot depth": template.rules.minimum_lot_depth_ft' in source


def test_streamlit_renders_not_regulated_far_correctly():
    source = Path("streamlit_app.py").read_text(encoding="utf-8")
    assert "Not regulated by the governing provision" in source
