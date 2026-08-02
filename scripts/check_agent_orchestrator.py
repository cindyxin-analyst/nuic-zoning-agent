from __future__ import annotations

from src.agent.dependencies import AgentDependencies
from src.agent.feasibility_orchestrator import run_feasibility_analysis
from src.agent.schemas import AgentRunRequest
from src.agent.tools import AgentTools
from src.calculations.unit_capacity import estimate_units_from_zoning_calculation
from src.calculations.zoning_calculator import calculate_property_zoning_envelope
from src.schemas.evidence_package import EvidenceChunk, EvidencePackage
from src.schemas.structured_zoning_answer import ZoningTopic
from src.schemas.unit_capacity import PlanningAssumptionSource, UnitCapacityAssumptions
from src.schemas.zoning_rules import ApprovalPath, ZoningRules


def _rules(*, coverage: float | None = 60.0, path: ApprovalPath = ApprovalPath.BY_RIGHT) -> ZoningRules:
    sources = [{"chunk_id": "stories", "document_id": "doc", "document_title": "Official Code", "section_title": "Height", "page_number": 1, "supporting_text": "Five stories.", "supports": [{"field": "story_limit_tiers", "item_index": 0}]}]
    if coverage is not None:
        sources.append({"chunk_id": "coverage", "document_id": "doc", "document_title": "Official Code", "section_title": "Coverage", "page_number": 2, "supporting_text": "Sixty percent coverage.", "supports": [{"field": "max_lot_coverage_pct", "item_index": None}]})
    return ZoningRules(permitted_uses=[], conditional_uses=[], bonus_based_rules=[], variance_dependent_rules=[], unknown_rules=[], max_stories=None, max_stories_approval_path=None, max_height_ft=None, max_lot_coverage_pct=coverage, min_front_setback_ft=None, min_rear_setback_ft=None, min_side_setback_ft=None, parking_rules=[], lot_size_conditions=[], story_limit_tiers=[{"description": "All lots", "min_lot_area_sq_ft": 1.0, "max_lot_area_sq_ft": None, "min_inclusive": True, "max_inclusive": False, "max_stories": 5, "approval_path": path}], frontage_conditions=[], affordable_housing_rules=[], uncertainties=[], source_sections=sources)


def _tools(*, rules: ZoningRules | None = None, address_failure: bool = False, missing_documents: bool = False) -> AgentTools:
    selected = rules or _rules()
    def address(value: str):
        if address_failure:
            raise RuntimeError("Offline simulated address failure")
        return {"normalized_address": "1 Test Street", "latitude": 40.7, "longitude": -74.0}
    def parcel(latitude: float, longitude: float):
        return {"block": "100", "lot": "1", "lot_area_sqft": 6675.0, "geometry": {"type": "Polygon", "coordinates": []}}
    def zoning(geometry):
        return {"base_zone": "R-1", "redevelopment_plan": None, "subdistrict": None, "overlay_zones": [], "historic_district": None, "warnings": [], "source_names": ["Official zoning"]}
    def documents(**kwargs):
        primary = None if missing_documents else {"document_id": "doc", "document_title": "Official Code", "document_type": "zoning_ordinance", "status": "active", "legal_status": "adopted"}
        return {"primary_document": primary, "supplemental_documents": [], "amendments": []}
    package = EvidencePackage(address="1 Test Street", evidence_prompt="Official evidence only.", requested_topics=[ZoningTopic.BUILDING_HEIGHT], chunks=[EvidenceChunk(chunk_id="stories", document_id="doc", document_title="Official Code", section_title="Height", page_number=1, text="Five stories.")])
    return AgentTools(AgentDependencies(resolve_address=address, resolve_parcel=parcel, get_zoning=zoning, resolve_documents=documents, build_evidence_package=lambda data: package, extract_rules=lambda value: selected, calculate_envelope=calculate_property_zoning_envelope, calculate_units=estimate_units_from_zoning_calculation))


def _print_case(label: str, result) -> None:
    print(label, "status=", result.status.value, "failure_stage=", result.failure_stage.value if result.failure_stage else None)
    for item in result.tool_trace:
        print(item.sequence, item.tool_name.value, item.status.value)


def main() -> None:
    """Run six completely offline Phase 10 orchestration scenarios."""
    _print_case("Case A", run_feasibility_analysis(AgentRunRequest(address="1 Test"), tools=_tools()))
    _print_case("Case B", run_feasibility_analysis(AgentRunRequest(address="1 Test"), tools=_tools(address_failure=True)))
    _print_case("Case C", run_feasibility_analysis(AgentRunRequest(address="1 Test"), tools=_tools(missing_documents=True)))
    _print_case("Case D", run_feasibility_analysis(AgentRunRequest(address="1 Test"), tools=_tools(rules=_rules(coverage=None))))
    _print_case("Case E", run_feasibility_analysis(AgentRunRequest(address="1 Test"), tools=_tools(rules=_rules(path=ApprovalPath.VARIANCE_DEPENDENT))))
    assumptions = UnitCapacityAssumptions(planning_efficiency_pct=78.0, average_unit_size_sq_ft=750.0, source=PlanningAssumptionSource.COMPANY_STANDARD, assumption_name="Offline scenario", notes=[])
    result = run_feasibility_analysis(AgentRunRequest(address="1 Test", include_preliminary_unit_capacity=True, unit_capacity_assumptions=assumptions), tools=_tools())
    _print_case("Case F", result)
    print("Case F disclaimer:", result.unit_capacity.estimate.disclaimer)


if __name__ == "__main__":
    main()
