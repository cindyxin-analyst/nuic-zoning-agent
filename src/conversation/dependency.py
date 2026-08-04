from src.schemas.conversation import RecalculationPlan

DEPENDENCIES = {
    "planning_efficiency": ("unit_capacity", "parking", "affordable_housing", "financial", "scenario_comparison"),
    "average_unit_size_sqft": ("unit_capacity", "unit_mix_counts", "parking", "affordable_housing", "financial", "scenario_comparison"),
    "unit_mix_percent": ("unit_mix_counts", "residential_rent_roll", "affordable_housing", "financial", "scenario_comparison"),
    "affordable_unit_pct": ("affordable_housing", "approval_path", "financial", "scenario_comparison"),
    "explicit_unit_counts": ("unit_capacity", "parking", "residential_rent_roll", "affordable_housing", "financial", "scenario_comparison"),
    "parking_spaces_per_unit": ("parking", "financial", "scenario_comparison"),
    "ground_floor_retail_sqft": ("planning_program", "unit_capacity", "parking", "building_code", "utility", "approval_path", "financial", "scenario_comparison"),
    "commercial_area_sqft": ("planning_program", "unit_capacity", "building_code", "utility", "approval_path", "financial", "scenario_comparison"),
    "building_code_assumptions": ("building_code", "utility", "approval_path", "professionals", "financial"),
    "courtyard_area_sqft": ("geometry", "unit_capacity", "financial", "scenario_comparison"),
    "courtyard_width_ft": ("geometry", "unit_capacity", "financial", "scenario_comparison"),
    "open_space_allocation_sqft": ("geometry", "unit_capacity", "financial", "scenario_comparison"),
    "preferred_building_depth_ft": ("geometry", "unit_capacity", "financial", "scenario_comparison"),
    "preferred_story_count": ("geometry", "unit_capacity", "approval_path", "financial", "scenario_comparison"),
    "preferred_ground_footprint_sqft": ("geometry", "unit_capacity", "financial", "scenario_comparison"),
    "accessory_structure_area_sqft": ("geometry", "parking", "approval_path", "financial", "scenario_comparison"),
    "massing_display_mode": ("geometry",),
}
FINANCIAL_PREFIXES = ("market_assumptions.", "cost_assumptions.", "target_yield", "parking_income_spaces")
ALL_CALCULATORS = ("geometry", "planning_program", "unit_capacity", "unit_mix_counts", "parking", "affordable_housing", "building_code", "utility", "approval_path", "professionals", "financial", "scenario_comparison")
RETRIEVAL = ("address_resolution", "parcel_resolution", "zoning_resolution", "pdf_ingestion", "document_indexing", "environmental_gis", "planning_discovery")


def build_recalculation_plan(current_state, assumption_patch):
    dirty = []
    for field in assumption_patch.accepted_changes:
        root = field.split(".")[0]
        nodes = ("financial", "scenario_comparison") if field.startswith(FINANCIAL_PREFIXES) else DEPENDENCIES.get(root, ("financial",))
        for node in nodes:
            if node not in dirty: dirty.append(node)
    return RecalculationPlan(
        changed_fields=list(assumption_patch.accepted_changes),
        dirty_nodes=dirty, calculators_to_run=dirty,
        calculators_to_skip=[item for item in ALL_CALCULATORS if item not in dirty],
        retrieval_steps_to_run=[], retrieval_steps_to_skip=list(RETRIEVAL),
        preserved_verified_facts=list(current_state.verified_rules),
        preserved_external_results=["property_context", "zoning_context", "environmental_constraints", "planning_precedents", "source_lineage"],
        reasoning_summary="Only deterministic calculators downstream of changed user assumptions are dirty; property and external results are preserved.",
        validation_status=assumption_patch.validation_status,
    )
