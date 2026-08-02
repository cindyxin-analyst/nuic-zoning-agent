from __future__ import annotations

from collections import Counter

from src.agent.dependencies import AgentDependencies
from src.agent.feasibility_orchestrator import run_feasibility_analysis
from src.agent.schemas import AgentRunRequest, AgentRunStatus, ToolExecutionStatus
from src.agent.tools import AgentTools
from src.schemas.evidence_package import EvidenceChunk, EvidencePackage
from src.schemas.structured_zoning_answer import ZoningTopic
from src.schemas.unit_capacity import PlanningAssumptionSource, UnitCapacityAssumptions
from src.schemas.zoning_rules import ApprovalPath, ZoningRules


def _rules(*, coverage: float | None = 60.0, path: ApprovalPath = ApprovalPath.BY_RIGHT) -> ZoningRules:
    sources = [
        {
            "chunk_id": "stories",
            "document_id": "doc",
            "document_title": "Official Code",
            "section_title": "Height",
            "page_number": 1,
            "supporting_text": "Lots may contain five stories.",
            "supports": [{"field": "story_limit_tiers", "item_index": 0}],
        }
    ]
    if coverage is not None:
        sources.append(
            {
                "chunk_id": "coverage",
                "document_id": "doc",
                "document_title": "Official Code",
                "section_title": "Coverage",
                "page_number": 2,
                "supporting_text": "Maximum lot coverage is sixty percent.",
                "supports": [{"field": "max_lot_coverage_pct", "item_index": None}],
            }
        )
    return ZoningRules(
        permitted_uses=[], conditional_uses=[], bonus_based_rules=[], variance_dependent_rules=[], unknown_rules=[],
        max_stories=None, max_stories_approval_path=None, max_height_ft=None,
        max_lot_coverage_pct=coverage, min_front_setback_ft=None, min_rear_setback_ft=None, min_side_setback_ft=None,
        parking_rules=[], lot_size_conditions=[],
        story_limit_tiers=[{"description": "All relevant test lots", "min_lot_area_sq_ft": 1.0, "max_lot_area_sq_ft": None, "min_inclusive": True, "max_inclusive": False, "max_stories": 5, "approval_path": path}],
        frontage_conditions=[], affordable_housing_rules=[], uncertainties=[], source_sections=sources,
    )


def _package() -> EvidencePackage:
    return EvidencePackage(
        address="1 Test Street, Jersey City, NJ",
        evidence_prompt="Use only official evidence.",
        requested_topics=[ZoningTopic.BUILDING_HEIGHT],
        chunks=[EvidenceChunk(chunk_id="stories", document_id="doc", document_title="Official Code", section_title="Height", page_number=1, text="Lots may contain five stories.")],
    )


def _dependencies(calls: list[str], *, rules: ZoningRules | None = None, address_error: Exception | None = None, missing_documents: bool = False) -> AgentDependencies:
    selected_rules = rules or _rules()

    def address(value: str):
        calls.append("resolve_address")
        if address_error:
            raise address_error
        return {"normalized_address": "1 Test Street, Jersey City, NJ", "latitude": 40.7, "longitude": -74.0}

    def parcel(latitude: float, longitude: float):
        calls.append("get_parcel")
        return {"block": "100", "lot": "1", "lot_area_sqft": 6675.0, "geometry": {"type": "Polygon", "coordinates": []}}

    def zoning(geometry):
        calls.append("get_zoning")
        return {"base_zone": "R-1", "redevelopment_plan": None, "subdistrict": None, "overlay_zones": [], "historic_district": None, "warnings": [], "source_names": ["Official zoning"]}

    def documents(**kwargs):
        calls.append("get_regulatory_documents")
        if missing_documents:
            return {"primary_document": None, "supplemental_documents": [], "amendments": []}
        return {"primary_document": {"document_id": "doc", "document_title": "Official Code", "document_type": "zoning_ordinance", "status": "active", "legal_status": "adopted", "applicable_sections": [], "local_path": None}, "supplemental_documents": [], "amendments": []}

    def evidence(data):
        calls.append("build_evidence_package")
        return _package()

    def extract(package):
        calls.append("extract_development_rules")
        return selected_rules

    from src.calculations.unit_capacity import estimate_units_from_zoning_calculation
    from src.calculations.zoning_calculator import calculate_property_zoning_envelope
    return AgentDependencies(resolve_address=address, resolve_parcel=parcel, get_zoning=zoning, resolve_documents=documents, build_evidence_package=evidence, extract_rules=extract, calculate_envelope=calculate_property_zoning_envelope, calculate_units=estimate_units_from_zoning_calculation)


def test_full_success_has_fixed_order_trace_report_and_evidence() -> None:
    calls: list[str] = []
    result = run_feasibility_analysis(AgentRunRequest(address="1 Test Street"), tools=AgentTools(_dependencies(calls)), run_id="run-1")
    assert result.status is AgentRunStatus.COMPLETED_WITH_WARNINGS
    assert [item.tool_name.value for item in result.tool_trace] == ["resolve_address", "get_parcel", "get_zoning", "get_regulatory_documents", "extract_development_rules", "calculate_development_envelope"]
    assert all(item.status is ToolExecutionStatus.SUCCEEDED for item in result.tool_trace)
    assert Counter(calls) == Counter({"resolve_address": 1, "get_parcel": 1, "get_zoning": 1, "get_regulatory_documents": 1, "build_evidence_package": 1, "extract_development_rules": 1})
    assert result.report_payload is not None
    assert [item.chunk_id for item in result.report_payload.evidence_references] == ["stories", "coverage"]
    assert "chain_of_thought" not in result.model_dump()


def test_address_failure_skips_every_downstream_tool() -> None:
    calls: list[str] = []
    result = run_feasibility_analysis(AgentRunRequest(address="bad"), tools=AgentTools(_dependencies(calls, address_error=RuntimeError("service unavailable"))))
    assert result.status is AgentRunStatus.FAILED
    assert result.failure_stage.value == "address"
    assert [item.status for item in result.tool_trace] == [ToolExecutionStatus.FAILED] + [ToolExecutionStatus.SKIPPED] * 5
    assert calls == ["resolve_address"]


def test_missing_documents_returns_partial_without_extraction() -> None:
    calls: list[str] = []
    result = run_feasibility_analysis(AgentRunRequest(address="1 Test Street"), tools=AgentTools(_dependencies(calls, missing_documents=True)))
    assert result.status is AgentRunStatus.PARTIAL
    assert result.report_payload is not None
    assert "extract_development_rules" not in calls
    assert result.tool_trace[-1].status is ToolExecutionStatus.SKIPPED
    assert [item.sequence for item in result.tool_trace] == [1, 2, 3, 4, 5, 6]


def test_missing_coverage_returns_partial_without_calculation() -> None:
    calls: list[str] = []
    result = run_feasibility_analysis(AgentRunRequest(address="1 Test Street"), tools=AgentTools(_dependencies(calls, rules=_rules(coverage=None))))
    assert result.status is AgentRunStatus.PARTIAL
    assert result.zoning_rules is not None
    assert result.zoning_calculation is None
    assert "max_lot_coverage_pct" in result.unresolved_inputs


def test_optional_unit_capacity_is_separate_seventh_tool() -> None:
    calls: list[str] = []
    assumptions = UnitCapacityAssumptions(planning_efficiency_pct=78.0, average_unit_size_sq_ft=750.0, source=PlanningAssumptionSource.COMPANY_STANDARD, assumption_name="Test assumptions", notes=[])
    result = run_feasibility_analysis(AgentRunRequest(address="1 Test Street", include_preliminary_unit_capacity=True, unit_capacity_assumptions=assumptions), tools=AgentTools(_dependencies(calls)))
    assert result.unit_capacity is not None and result.unit_capacity.estimate is not None
    assert result.tool_trace[-1].tool_name.value == "calculate_preliminary_unit_capacity"
    assert "not a zoning entitlement" in result.unit_capacity.estimate.disclaimer
    assert result.report_payload.planning_assumptions == assumptions


def test_variance_scenario_completes_with_warnings() -> None:
    result = run_feasibility_analysis(AgentRunRequest(address="1 Test Street"), tools=AgentTools(_dependencies([], rules=_rules(path=ApprovalPath.VARIANCE_DEPENDENT))))
    assert result.status is AgentRunStatus.COMPLETED_WITH_WARNINGS
    assert result.zoning_calculation.envelope.calculation_basis.value == "variance_scenario"
