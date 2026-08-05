"""Generate a source-scoped property calculation acceptance report offline."""

from __future__ import annotations

import argparse
import json
import os
import sys
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def configure_runtime(*, allow_remote: bool) -> None:
    if allow_remote:
        if os.environ.get("NUIC_ALLOW_REMOTE_ACCEPTANCE") != "1":
            raise SystemExit(
                "--allow-remote also requires NUIC_ALLOW_REMOTE_ACCEPTANCE=1"
            )
        return
    # Set before importing project modules. Do not load the project .env.
    os.environ["NUIC_STORAGE_MODE"] = "local"
    os.environ["NUIC_ENVIRONMENT"] = "test"


def _numeric(value, units, *, status="verified", origin="regulatory_rule", document=None):
    from src.schemas.development_scenario import (
        ScenarioEvidenceReference, ScenarioInputOrigin, ScenarioInputStatus,
        ScenarioNumericInput,
    )
    refs = [ScenarioEvidenceReference(document_id=document, section_id="fixture-rule")] if document else []
    return ScenarioNumericInput(
        value=Decimal(str(value)) if value is not None else None,
        units=units,
        status=ScenarioInputStatus(status),
        origin=ScenarioInputOrigin(origin),
        source_refs=refs,
    )


def _fixture(case):
    from src.schemas.development_scenario import (
        DensityLimitInput, DevelopmentScenarioAssumptions, DevelopmentScenarioInputs,
        DevelopmentScenarioParcelInputs, DevelopmentScenarioRuleInputs,
        OpenSpaceRequirementInput, ParkingRatioInput, ScenarioEvidenceReference,
        ScenarioInputStatus, SetbackInputs,
    )
    document = case["document_id"]
    parcel = DevelopmentScenarioParcelInputs(
        lot_area_sqft=_numeric(case["area"], "sqft", origin="parcel_fact", document="parcel:offline_fixture"),
        lot_width_ft=_numeric(case["width"], "ft", origin="parcel_fact", document="parcel:offline_fixture"),
        lot_depth_ft=_numeric(case["depth"], "ft", origin="parcel_fact", document="parcel:offline_fixture"),
        parcel_shape_status="rectangular",
    )
    not_separate = ScenarioInputStatus.NOT_SEPARATELY_REGULATED
    refs = [ScenarioEvidenceReference(document_id=document, section_id="fixture-rule")]
    rules = DevelopmentScenarioRuleInputs(
        max_lot_coverage_pct=_numeric(case.get("coverage"), "%", status=("verified" if case.get("coverage") else not_separate.value), document=document),
        max_stories=_numeric(case["stories"], "stories", document=document),
        max_height_ft=_numeric(case["height"], "ft", document=document),
        far=_numeric(None, None, status=not_separate.value, document=document),
        setbacks=SetbackInputs(
            front_ft=_numeric(case["front"], "ft", document=document),
            rear_ft=_numeric(case["rear"], "ft", document=document),
            side_left_ft=_numeric(case["side"], "ft", document=document),
            side_right_ft=_numeric(case["side"], "ft", document=document),
        ),
        density_limit=DensityLimitInput(status=not_separate, source_refs=refs),
        parking_ratio=ParkingRatioInput(
            rate=Decimal(str(case["parking"])), basis="spaces_per_unit",
            status=ScenarioInputStatus.VERIFIED, source_refs=refs,
        ),
        open_space_requirement=OpenSpaceRequirementInput(status=not_separate, source_refs=refs),
    )
    assumptions = DevelopmentScenarioAssumptions(
        planning_efficiency_pct=_numeric(80, "%", status="user_assumption", origin="user_assumption"),
        average_unit_size_sqft=_numeric(750, "sqft/unit", status="user_assumption", origin="user_assumption"),
        ground_floor_nonresidential_sqft=_numeric(0, "sqft", status="user_assumption", origin="user_assumption"),
    )
    return DevelopmentScenarioInputs(parcel=parcel, rules=rules, assumptions=assumptions)


CASES = (
    {"fixture_id": "r1_non_rdp", "address": "R-1 offline fixture", "zoning": "R-1", "document_id": "jersey_city_ldo", "area": 5000, "width": 50, "depth": 100, "stories": 3, "height": 35, "coverage": 85, "front": 10, "rear": 25, "side": 3, "parking": 1},
    {"fixture_id": "jackson_hill", "address": "Jackson Hill offline fixture", "zoning": "Jackson Hill RDP", "document_id": "jackson_hill_rdp", "area": 6000, "width": 60, "depth": 100, "stories": 4, "height": 45, "coverage": None, "front": 5, "rear": 20, "side": 5, "parking": 0.75},
    {"fixture_id": "journal_square_2060", "address": "Journal Square 2060 offline fixture", "zoning": "Journal Square 2060 RDP", "document_id": "journal_square_2060_rdp", "area": 7500, "width": 75, "depth": 100, "stories": 8, "height": 95, "coverage": None, "front": 0, "rear": 20, "side": 0, "parking": 0.5},
)


def build_report() -> list[dict]:
    from src.current_property_state import build_current_property_state
    from src.services.development_options_service import build_development_options
    rows = []
    for case in CASES:
        inputs = _fixture(case)
        options = build_development_options(
            scenario_inputs=inputs,
            normalized_address=case["address"],
            legal_pathway_findings=(),
        ).model_dump(mode="json")
        analysis = {
            "property_summary": {"normalized_address": case["address"]},
            "scenario_inputs": inputs.model_dump(mode="json"),
            "development_options": options,
            "approval_path": {"project_path_type": "By-right zoning review"},
            "sources": [{"document_id": case["document_id"], "source_id": case["document_id"]}],
        }
        state = build_current_property_state(case["address"], {
            "location": {"matched_address": case["address"]},
            "parcel": {"lot_area_sqft": case["area"], "lot_width_ft": case["width"], "lot_depth_ft": case["depth"]},
            "base_zoning": {"zone": case["zoning"]},
            "applicable_documents": [{"document_id": case["document_id"]}],
            "development_analysis": analysis,
        })
        current_options = state.development_analysis["development_options"]
        maximum = current_options["maximum_by_right"]
        calc = (maximum.get("representative_result") or {}).get("calculations") or {}
        rule = inputs.rules
        rows.append({
            "fixture_id": case["fixture_id"], "normalized_address": case["address"],
            "applicable_zoning": case["zoning"], "applicable_document_ids": [case["document_id"]],
            "parcel_area": _input(rule_input=inputs.parcel.lot_area_sqft),
            "lot_width": _input(rule_input=inputs.parcel.lot_width_ft),
            "lot_depth": _input(rule_input=inputs.parcel.lot_depth_ft),
            "selected_stories_tier": rule.max_stories.metadata or "fixture selected tier",
            "selected_maximum_stories": _input(rule_input=rule.max_stories),
            "selected_height_tier": rule.max_height_ft.metadata or "fixture selected tier",
            "selected_maximum_height": _input(rule_input=rule.max_height_ft),
            "front_setback": _input(rule_input=rule.setbacks.front_ft),
            "rear_setback": _input(rule_input=rule.setbacks.rear_ft),
            "side_setback": {"left": _input(rule_input=rule.setbacks.side_left_ft), "right": _input(rule_input=rule.setbacks.side_right_ft)},
            "lot_coverage_status": rule.max_lot_coverage_pct.status.value,
            "density_status": rule.density_limit.status.value,
            "parking": {"status": rule.parking_ratio.status.value, "formula": rule.parking_ratio.basis},
            "footprint_range": maximum.get("footprint_range_sqft"),
            "gfa_range": maximum.get("gross_floor_area_range_sqft"),
            "net_residential_range": maximum.get("net_residential_area_range_sqft"),
            "unit_range": maximum.get("unit_range"),
            "parking_range": maximum.get("parking_range"),
            "approval_path": "By-right zoning review",
            "remaining_blockers": maximum.get("unresolved_items") or [],
            "verified_derived_property_facts": state.verified_property_facts,
            "source_lineage": {
                "maximum_stories": _refs(rule.max_stories.source_refs),
                "maximum_height": _refs(rule.max_height_ft.source_refs),
                "front_setback": _refs(rule.setbacks.front_ft.source_refs),
                "rear_setback": _refs(rule.setbacks.rear_ft.source_refs),
                "side_setbacks": _refs([*rule.setbacks.side_left_ft.source_refs, *rule.setbacks.side_right_ft.source_refs]),
                "lot_coverage": _refs(rule.max_lot_coverage_pct.source_refs),
                "density": _refs(rule.density_limit.source_refs),
                "parking": _refs(rule.parking_ratio.source_refs),
                "open_space": _refs(rule.open_space_requirement.source_refs),
            },
            "calculation_statuses": {key: value.get("status") for key, value in calc.items()},
        })
    return rows


def _input(*, rule_input):
    return {"value": rule_input.value, "status": rule_input.status.value, "source": [ref.model_dump(mode="json") for ref in rule_input.source_refs]}


def _refs(refs):
    unique = {(ref.document_id, ref.section_id, ref.page_number): ref for ref in refs}
    return [ref.model_dump(mode="json") for ref in unique.values()]


def write_report(rows: list[dict], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "property_calculation_acceptance.json"
    text_path = output_dir / "property_calculation_acceptance.txt"
    json_path.write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    lines = []
    for row in rows:
        lines.extend([
            f"{row['fixture_id']} · {row['applicable_zoning']}",
            f"  documents: {', '.join(row['applicable_document_ids'])}",
            f"  footprint: {row['footprint_range']}", f"  GFA: {row['gfa_range']}",
            f"  net residential: {row['net_residential_range']}", f"  units: {row['unit_range']}",
            f"  parking: {row['parking_range']}", f"  blockers: {row['remaining_blockers']}",
        ])
    text_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, text_path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--allow-remote", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "artifacts" / "acceptance")
    args = parser.parse_args(argv)
    configure_runtime(allow_remote=args.allow_remote)
    paths = write_report(build_report(), args.output_dir)
    print("\n".join(str(path) for path in paths))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
