from __future__ import annotations
from copy import deepcopy
from decimal import Decimal, ROUND_FLOOR

from src.approval_path.integration import analyze_approval_path
from src.conversation.dependency import build_recalculation_plan
from src.conversation.history import append_version, make_version
from src.financial.scenario import calculate_scenario_financial_feasibility
from src.schemas.conversation import RecalculationDiff


def _units(scenario, assumptions):
    if assumptions.explicit_unit_counts is not None: return sum(assumptions.explicit_unit_counts.values())
    net = scenario.get("residential_net_area_sqft") or scenario.get("net_residential_area_sqft") or scenario.get("net_residential_area")
    if net is None:
        gross = scenario.get("residential_gross_area_sqft") or scenario.get("gross_floor_area_sqft") or scenario.get("gross_floor_area")
        retail = assumptions.ground_floor_retail_sqft or assumptions.commercial_area_sqft or Decimal(0)
        if gross is not None: net = max(Decimal(0), Decimal(str(gross)) - retail)
    if net is None or assumptions.average_unit_size_sqft is None: return scenario.get("residential_units_total") or scenario.get("unit_count")
    efficiency = assumptions.planning_efficiency or Decimal(1)
    return int((Decimal(str(net)) * efficiency / assumptions.average_unit_size_sqft).to_integral_value(rounding=ROUND_FLOOR))


def _unit_range(scenario, assumptions):
    area_range = scenario.get("net_residential_area_range_sqft")
    if (
        not isinstance(area_range, (list, tuple))
        or len(area_range) != 2
        or assumptions.average_unit_size_sqft is None
    ):
        return None
    efficiency = assumptions.planning_efficiency
    if efficiency is None:
        return None
    return [
        int(
            (
                Decimal(str(area)) * efficiency
                / assumptions.average_unit_size_sqft
            ).to_integral_value(rounding=ROUND_FLOOR)
        )
        for area in area_range
    ]


def _mix_counts(total, assumptions):
    if assumptions.explicit_unit_counts is not None: return assumptions.explicit_unit_counts
    if total is None or not assumptions.unit_mix_percent: return {}
    counts, remaining = {}, total
    items = list(assumptions.unit_mix_percent.items())
    for kind, pct in items[:-1]:
        counts[kind] = int((Decimal(total) * pct).to_integral_value(rounding=ROUND_FLOOR)); remaining -= counts[kind]
    counts[items[-1][0]] = remaining
    return counts


def _output_snapshot(scenarios, financial, approval):
    output = {}
    for identifier, scenario in scenarios.items():
        output[f"{identifier}.estimated_units"] = scenario.get("residential_units_total")
        output[f"{identifier}.unit_range"] = scenario.get("unit_range")
        output[f"{identifier}.parking"] = scenario.get("parking_spaces")
        output[f"{identifier}.ground_footprint_sqft"] = scenario.get("ground_footprint_sqft")
        output[f"{identifier}.gross_envelope_sqft"] = scenario.get("gross_envelope_sqft")
        output[f"{identifier}.gfa_by_story"] = scenario.get("gfa_by_story")
        output[f"{identifier}.geometry_status"] = scenario.get("geometry_status")
        output[f"{identifier}.massing_status"] = (scenario.get("preliminary_massing") or {}).get("massing_status")
    for identifier, result in financial.items():
        data = result.model_dump() if hasattr(result, "model_dump") else result
        for key in ("gross_residential_rent_annual", "net_operating_income", "total_development_cost", "yield_on_cost"):
            output[f"{identifier}.{key}"] = data.get(key)
    for identifier, result in approval.items():
        data = result.model_dump() if hasattr(result, "model_dump") else result
        output[f"{identifier}.approval_path"] = data.get("project_path_type")
    return output


def recalculate_property_scenarios(current_state, assumption_patch):
    if assumption_patch.validation_status not in {"Valid", "Partially Valid"}:
        raise ValueError("INVALID_ASSUMPTION_VALUE")
    state = deepcopy(current_state)
    before_assumptions = state.current_assumptions
    from src.conversation.patches import apply_assumption_patch
    reapplied, updated = apply_assumption_patch(before_assumptions, assumption_patch.accepted_changes, source_message_id=assumption_patch.source_message_id)
    if updated is None: raise ValueError("RECALCULATION_FAILED")
    plan = build_recalculation_plan(state, reapplied)
    before_outputs = _output_snapshot(state.current_scenarios, state.current_financial_results, state.current_approval_paths)
    new_scenarios, new_financial, new_approval = deepcopy(state.current_scenarios), deepcopy(state.current_financial_results), deepcopy(state.current_approval_paths)
    for identifier, existing in new_scenarios.items():
        scenario = deepcopy(existing)
        if "geometry" in plan.calculators_to_run and state.property_context.get("parcel_geometry"):
            from src.geometry.service import analyze_geometry
            geometry_assumptions = {
                key: getattr(updated, key) for key in (
                    "courtyard_area_sqft", "courtyard_width_ft",
                    "open_space_allocation_sqft", "preferred_building_depth_ft",
                    "preferred_ground_footprint_sqft", "accessory_structure_area_sqft",
                ) if getattr(updated, key) is not None
            }
            geometry_scenario = {
                **scenario, "scenario_id": identifier,
                "story_count": updated.preferred_story_count or scenario.get("story_count") or scenario.get("stories"),
            }
            geometry_record = analyze_geometry(
                property_context=state.property_context,
                verified_zoning_rules=state.verified_rules,
                parcel_geometry=state.property_context["parcel_geometry"],
                source_crs=state.property_context.get("geometry_crs", "EPSG:4326"),
                street_adjacencies=state.property_context.get("street_adjacencies", []),
                scenario=geometry_scenario,
                geometry_assumptions=geometry_assumptions,
                environmental_constraints=state.environmental_constraints,
            )
            geometry = geometry_record["buildable_envelope"]
            scenario.update({
                "parcel_geometry_analysis": geometry_record["parcel_geometry_analysis"].model_dump(mode="json"),
                "buildable_envelope": geometry.model_dump(mode="json"),
                "preliminary_massing": geometry_record["preliminary_massing"].model_dump(mode="json"),
                "geometry_status": geometry.calculation_status,
                "geometry_limitations": geometry.missing_geometry_inputs + geometry.warnings,
                "ground_footprint_sqft": geometry.estimated_ground_footprint_sqft,
                "gross_envelope_sqft": geometry.estimated_total_gross_envelope_sqft,
                "gfa_by_story": geometry.estimated_gfa_by_story,
            })
            if geometry.calculation_status == "Calculated":
                scenario["gross_floor_area_sqft"] = geometry.estimated_total_gross_envelope_sqft
            else:
                scenario.pop("gross_floor_area_sqft", None)
        total = _units(scenario, updated)
        calculated_unit_range = _unit_range(scenario, updated)
        scenario["scenario_id"] = identifier
        scenario["residential_units_total"] = total
        if calculated_unit_range is not None:
            scenario["unit_range"] = calculated_unit_range
        scenario["residential_unit_mix"] = _mix_counts(total, updated)
        if updated.ground_floor_retail_sqft is not None:
            scenario["commercial_area_sqft"] = updated.ground_floor_retail_sqft
            gross = scenario.get("residential_gross_area_sqft") or scenario.get("gross_floor_area_sqft")
            if gross is not None: scenario["residential_net_area_sqft"] = max(Decimal(0), Decimal(str(gross)) - updated.ground_floor_retail_sqft)
        if updated.parking_spaces_per_unit is not None and total is not None:
            scenario["parking_spaces"] = int((Decimal(total) * updated.parking_spaces_per_unit).to_integral_value(rounding=ROUND_FLOOR))
        if updated.parking_spaces_per_unit is not None and calculated_unit_range is not None:
            scenario["parking_range"] = [
                int((Decimal(units) * updated.parking_spaces_per_unit).to_integral_value(rounding=ROUND_FLOOR))
                for units in calculated_unit_range
            ]
        new_scenarios[identifier] = scenario
        if "approval_path" in plan.calculators_to_run:
            result = analyze_approval_path(
                property_context=state.property_context, zoning_context=state.zoning_context,
                zoning_rules=state.verified_rules, scenario=scenario,
                procedural_requirements=[], environmental_constraints=state.environmental_constraints,
                building_assumptions=updated.building_code_assumptions.model_dump() if updated.building_code_assumptions else {},
                planning_precedents=state.planning_precedents,
            )
            new_approval[identifier] = result["approval_path"]
        if "financial" in plan.calculators_to_run and updated.market_assumptions and updated.cost_assumptions:
            new_financial[identifier] = calculate_scenario_financial_feasibility(
                scenario, updated.market_assumptions, updated.cost_assumptions,
                environmental_constraints=state.environmental_constraints,
                approval_path=new_approval.get(identifier),
                target_yield=updated.target_yield,
            )
    state.current_assumptions = updated
    state.current_scenarios, state.current_financial_results, state.current_approval_paths = new_scenarios, new_financial, new_approval
    after_outputs = _output_snapshot(new_scenarios, new_financial, new_approval)
    changed_outputs = {key: {"before": before_outputs.get(key), "after": value} for key, value in after_outputs.items() if before_outputs.get(key) != value}
    verified = {
        **{key: state.property_context.get(key) for key in ("block", "lot", "lot_area_sqft") if key in state.property_context},
        **{key: state.zoning_context.get(key) for key in ("base_zoning", "redevelopment_plan", "historic_district") if key in state.zoning_context},
        **{key: state.verified_rules.get(key) for key in ("max_height_ft", "max_stories") if key in state.verified_rules},
    }
    diff = RecalculationDiff(
        changed_assumptions={field: {"before": reapplied.previous_values.get(field), "after": reapplied.updated_values.get(field)} for field in reapplied.accepted_changes},
        unchanged_assumptions=[key for key in type(before_assumptions).model_fields if key not in {f.split(".")[0] for f in reapplied.accepted_changes}],
        changed_outputs=changed_outputs, unchanged_verified_facts=verified,
        new_warnings=[item for item in state.warnings if item not in current_state.warnings],
        resolved_warnings=[item for item in current_state.warnings if item not in state.warnings],
        source_changes=[],
    )
    version = make_version(state, assumptions=updated, parent_version_id=current_state.current_version_id, changed_fields=list(reapplied.accepted_changes), summary="Updated " + ", ".join(reapplied.accepted_changes), created_by="user", source_message_id=reapplied.source_message_id)
    version.scenario_results, version.financial_results, version.approval_path_results = new_scenarios, new_financial, new_approval
    append_version(state, version)
    from src.conversation.followup_alignment import rebuild_current_development_analysis

    state.current_development_analysis = rebuild_current_development_analysis(state)
    state.last_successful_recalculation = version.created_at
    return state, plan, diff, version
