EDITABLE_ASSUMPTION_FIELDS = frozenset({
    "planning_efficiency", "average_unit_size_sqft", "unit_mix_percent",
    "explicit_unit_counts", "parking_spaces_per_unit", "ground_floor_retail_sqft",
    "commercial_area_sqft", "parking_income_spaces", "target_yield",
    "courtyard_area_sqft", "courtyard_width_ft", "open_space_allocation_sqft",
    "preferred_building_depth_ft", "preferred_story_count",
    "preferred_ground_footprint_sqft", "accessory_structure_area_sqft",
    "massing_display_mode",
    "market_assumptions.residential_rent_by_unit_type",
    "market_assumptions.commercial_rent_per_sqft_annual",
    "market_assumptions.parking_income_per_space_monthly",
    "market_assumptions.other_income_per_unit_monthly",
    "market_assumptions.residential_vacancy_rate",
    "market_assumptions.commercial_vacancy_rate",
    "market_assumptions.operating_expense_ratio",
    "market_assumptions.management_fee_rate",
    "market_assumptions.replacement_reserve_per_unit_annual",
    "cost_assumptions.hard_cost_per_gross_sqft",
    "cost_assumptions.residential_hard_cost_per_sqft",
    "cost_assumptions.commercial_hard_cost_per_sqft",
    "cost_assumptions.parking_hard_cost_per_space",
    "cost_assumptions.soft_cost_rate", "cost_assumptions.contingency_rate",
    "cost_assumptions.financing_cost_rate", "cost_assumptions.acquisition_cost",
    "cost_assumptions.professional_fee_allowance",
    "cost_assumptions.permit_and_agency_fee_allowance",
    "building_code_assumptions.project_type",
    "building_code_assumptions.construction_type",
    "building_code_assumptions.sprinklered",
    "building_code_assumptions.elevator_proposed",
    "building_code_assumptions.change_of_use",
})

VERIFIED_FACT_FIELDS = frozenset({
    "block", "lot", "parcel_geometry", "lot_area", "lot_area_sqft",
    "base_zoning", "redevelopment_plan", "overlay", "historic_status",
    "max_height", "max_height_ft", "maximum_height", "max_stories",
    "maximum_stories", "setbacks", "parking_rules", "environmental_findings",
    "front_setback_ft", "rear_setback_ft", "side_setback_ft",
    "min_front_setback_ft", "min_rear_setback_ft", "min_side_setback_ft",
    "precedent_final_decision", "regulatory_authority", "rule_verified",
    "fail_closed", "applicable_document_ids", "verified_rules",
})

SENSITIVE_INPUT_FIELDS = frozenset({
    "url", "source_url", "raw_sql", "internal_path", "file_path", "api_key",
    "credentials", "authorization", "private_url",
})

UNIT_MIX_TOLERANCE_DEFAULT = "0.001"
