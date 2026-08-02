from fastapi.testclient import TestClient
import pytest

from src.api import create_app
from src.approval_path import (
    build_approval_path, determine_board_and_land_use_route,
    get_jcmua_review_requirements, screen_building_code_feasibility,
    validate_approval_dependencies,
)
from src.external_sources.registry import get_agency_source_registry
from src.property_question_topics import classify_approval_question
from src.approval_path.runtime import analysis_cache_key
from src.schemas.approval_path import (
    AgencyReviewRequirement, ApprovalPathResult, ApprovalPathStep,
    BuildingCodeAssumptions, BuildingCodeScreeningResult, UtilityReviewResult,
)


def test_agency_review_requirement_schema():
    item = AgencyReviewRequirement(requirement_id="x", agency="JCMUA", agency_level="local", review_type="sewer", trigger_type="project", trigger_description="units", trigger_status="Detected", requirement_status="Requires Agency Confirmation", applicability_status="Potentially Applicable")
    assert item.requirement_status == "Requires Agency Confirmation"


def test_controlled_status_values():
    with pytest.raises(Exception):
        AgencyReviewRequirement(requirement_id="x", agency="a", agency_level="a", review_type="a", trigger_type="a", trigger_description="a", trigger_status="a", requirement_status="Definitely", applicability_status="a")


def test_utility_review_result_schema_and_capacity_defaults():
    result = UtilityReviewResult()
    assert result.sewer_capacity_verified is None
    assert result.gas_availability_verified is None


def test_building_code_screening_schema():
    result = screen_building_code_feasibility({"stories": 4}, {})
    assert isinstance(result, BuildingCodeScreeningResult)
    assert "compliant" not in result.overall_conclusion.casefold()


def test_approval_path_step_and_result_schema():
    step = ApprovalPathStep(step_id="a", sequence=1, phase="x", title="x", description="x", trigger="x", status="Required")
    assert ApprovalPathResult(project_path_type="x", steps=[step], overall_status="x").steps


def test_sources_registered_and_optional():
    sources = get_agency_source_registry()
    assert {"jcmua", "jersey_city_construction_code"} <= {s.source_id for s in sources}
    assert not any(s.required_for_startup for s in sources)


@pytest.mark.parametrize("scenario", [
    {"new_construction": True},
    {"unit_count": 4, "change_of_use": True},
])
def test_utility_triggers_and_never_assumes_capacity(scenario):
    result = get_jcmua_review_requirements({"existing_units": 1}, scenario)
    assert result.utility_requirements
    assert result.sewer_capacity_verified is None
    assert result.gas_availability_verified is None


def test_stormwater_constraint_triggers_review():
    result = get_jcmua_review_requirements({}, {}, {"findings": ["stormwater review"]})
    assert result.stormwater_management_review_likely is True


def test_building_screening_deterministic_triggers():
    result = screen_building_code_feasibility(
        {"stories": 4, "unit_count": 6, "gross_floor_area_sqft": 12000},
        BuildingCodeAssumptions(new_construction=True, principal_use="residential", elevator_proposed=True),
    )
    assert result.probable_use_groups == ["R"]
    assert result.sprinkler_likely_required is True
    assert result.elevator_review_required is True
    assert result.accessibility_review_required is True
    assert "construction type" in result.missing_inputs


def test_mixed_use_change_and_rehab_screening():
    result = screen_building_code_feasibility({}, {"principal_use": "residential", "secondary_uses": ["retail"], "change_of_use": True, "rehabilitation": True})
    assert result.probable_mixed_use is True
    assert result.change_of_use_trigger is True
    assert result.rehabilitation_subcode_may_apply is True


def test_board_routes_and_precedent_not_controlling():
    admin = determine_board_and_land_use_route({}, [], {}, [{"board_type": "Zoning Board"}])
    assert admin["board_route"] is None
    zoning = determine_board_and_land_use_route({}, [], {"relief": "use variance"})
    assert zoning["board_route"] == "Zoning Board of Adjustment"
    planning = determine_board_and_land_use_route({}, [], {"application": "subdivision"})
    assert planning["board_route"] == "Planning Board"


def test_approval_path_dependency_order_and_co_final():
    utility = get_jcmua_review_requirements({}, {"new_construction": True})
    code = screen_building_code_feasibility({"stories": 3}, {"new_construction": True})
    path = build_approval_path({}, {}, {}, {"new_construction": True}, [], {}, utility, code)
    ids = [s.step_id for s in path.steps]
    assert ids.index("building_permit") > ids.index("building_code_review")
    assert ids[-1] == "certificate_of_occupancy"
    assert "jcmua_review" in ids


def test_dependency_cycle_fails_closed():
    a = ApprovalPathStep(step_id="a", sequence=1, phase="x", title="a", description="a", trigger="x", status="Required", prerequisites=["b"])
    b = ApprovalPathStep(step_id="b", sequence=2, phase="x", title="b", description="b", trigger="x", status="Required", prerequisites=["a"])
    assert validate_approval_dependencies([a, b]) == (False, ["DEPENDENCY_CYCLE"])


@pytest.mark.parametrize("question,intent", [
    ("What approvals do I need?", "approval_sequence"),
    ("Is sewer capacity available?", "sewer_capacity"),
    ("Is this code compliant?", "code_compliance"),
    ("Which board do I go to?", "board_route"),
    ("Do I need an architect?", "professionals"),
])
def test_question_router_approval_intents(question, intent):
    assert classify_approval_question(question) == intent


def test_api_and_health_public_safe():
    client = TestClient(create_app())
    health = client.get("/health/agency-sources")
    assert health.status_code == 200
    text = health.text.casefold()
    assert "http" not in text and "credential" not in text and "internal_path" not in text
    response = client.post("/approval-path/analyze", json={"property_context": {}, "scenario": {"new_construction": True}})
    assert response.status_code == 200
    body = response.text.casefold()
    assert "internal_path" not in body and "raw pdf" not in body


def test_api_rejects_arbitrary_source_url():
    response = TestClient(create_app()).post("/approval-path/analyze", json={"property_context": {}, "scenario": {"source_url": "http://127.0.0.1"}})
    assert response.status_code == 422


def test_utility_source_failure_returns_not_verified():
    result = get_jcmua_review_requirements({}, {"new_construction": True}, source_available=False)
    assert result.overall_status == "Source Unavailable"
    assert result.sewer_capacity_verified is None


def test_building_code_source_unavailable():
    result = screen_building_code_feasibility({}, {}, source_available=False)
    assert result.screening_status == "Source Unavailable"


def test_scenario_change_invalidates_approval_cache():
    common = dict(property_context={"parcel": "1"}, zoning_rule_version="1",
                  environmental_result_version="1", utility_assumption_version="1",
                  building_code_assumption_version="1")
    assert analysis_cache_key(scenario={"units": 1}, **common) != analysis_cache_key(scenario={"units": 2}, **common)
