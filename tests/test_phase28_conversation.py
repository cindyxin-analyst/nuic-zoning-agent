from copy import deepcopy
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from src.api import create_app
from src.conversation.dependency import build_recalculation_plan
from src.conversation.history import compare_scenario_versions, fingerprint
from src.conversation.intent import classify_follow_up_intent, extract_assumption_changes
from src.conversation.patches import apply_assumption_patch, validate_development_assumptions
from src.conversation.repository import InMemoryConversationStateRepository
from src.conversation.service import (
    create_property_conversation, explain_calculation, handle_follow_up,
    reset_to_baseline_assumptions, restore_scenario_version,
    undo_last_assumption_change,
)
from src.conversation.streamlit_adapter import append_chat_message_once
from src.schemas.approval_path import BuildingCodeAssumptions
from src.schemas.conversation import *
from src.schemas.financial import CostAssumptions, MarketAssumptions

D = Decimal


def assumptions():
    return DevelopmentAssumptions(
        assumption_set_id="a", planning_efficiency=D(".8"),
        average_unit_size_sqft=D("650"),
        unit_mix_percent={"one_bedroom": D(".6"), "two_bedroom": D(".4")},
        parking_spaces_per_unit=D(".5"),
        market_assumptions=MarketAssumptions(
            assumption_set_id="m", residential_rent_by_unit_type={"one_bedroom":D("2500"),"two_bedroom":D("3200")},
            residential_vacancy_rate=D(".05"), operating_expense_ratio=D(".3"),
            management_fee_rate=D(".04"), replacement_reserve_per_unit_annual=D("300"),
            source_type="User-Provided Assumption",
        ),
        cost_assumptions=CostAssumptions(
            assumption_set_id="c", hard_cost_per_gross_sqft=D("300"),
            parking_hard_cost_per_space=D("0"), professional_fee_allowance=D("100000"),
            soft_cost_rate=D(".15"), contingency_rate=D(".08"), financing_cost_rate=D(".07"),
            developer_fee_rate=D(".03"), acquisition_cost=D("500000"), closing_cost=D("20000"),
            permit_and_agency_fee_allowance=D("50000"), source_type="User-Provided Assumption",
        ),
        building_code_assumptions=BuildingCodeAssumptions(principal_use="residential"),
    )


def make_state(repo=None):
    return create_property_conversation(
        address="1 Main St", property_context={"block":"1","lot":"2","lot_area_sqft":5000},
        zoning_context={"base_zoning":"R-1"}, verified_rules={"max_height_ft":65,"max_stories":6},
        applicable_document_ids=["ldo"], assumptions=assumptions(),
        scenarios={
            "conservative":{"scenario_id":"conservative","residential_gross_area_sqft":20000,"residential_net_area_sqft":16000},
            "by_right":{"scenario_id":"by_right","residential_gross_area_sqft":24000,"residential_net_area_sqft":19000},
            "upside":{"scenario_id":"upside","residential_gross_area_sqft":30000,"residential_net_area_sqft":24000},
        },
        environmental_constraints={"findings":["flood"]}, planning_precedents=[{"case_id":"p1"}],
        session_id="session", repository=repo or InMemoryConversationStateRepository(),
    )


def test_conversation_schemas():
    a=assumptions()
    intent=FollowUpIntent(intent_type="Show Current Assumptions")
    patch=AssumptionPatch(patch_id="p",requested_changes={},validation_status="Invalid")
    plan=RecalculationPlan(changed_fields=[],dirty_nodes=[],calculators_to_run=[],calculators_to_skip=[],retrieval_steps_to_run=[],retrieval_steps_to_skip=[],preserved_verified_facts=[],preserved_external_results=[],reasoning_summary="x",validation_status="x")
    diff=RecalculationDiff()
    response=PropertyFollowUpResponse(intent=intent,answer="x",response_status="Answered")
    assert a.version == 1 and patch and plan and diff and response


def test_editable_allowlist_and_verified_denial():
    current=assumptions()
    patch, updated=apply_assumption_patch(current,{"average_unit_size_sqft":D("750")})
    assert updated.average_unit_size_sqft == D("750")
    denied, no_update=apply_assumption_patch(current,{"max_height_ft":100})
    assert no_update is None and denied.rejected_changes["max_height_ft"]=="VERIFIED_FACT_EDIT_REJECTED"


def test_unknown_field_rejected_and_state_unchanged():
    current=assumptions(); before=current.model_dump()
    patch,updated=apply_assumption_patch(current,{"magic_profit":10})
    assert updated is None and current.model_dump()==before


def test_unit_mix_validation_not_normalized():
    patch,updated=apply_assumption_patch(assumptions(),{"unit_mix_percent":{"one_bedroom":D(".6"),"two_bedroom":D(".5")}})
    assert updated is None and any("not normalized" in error for error in patch.validation_errors)


def test_ranges_and_negative_cost():
    assert validate_development_assumptions(assumptions().model_copy(update={"planning_efficiency":D("1.1")}))
    patch,updated=apply_assumption_patch(assumptions(),{"cost_assumptions.hard_cost_per_gross_sqft":D("-1")})
    assert updated is None


def test_ambiguous_rent_period():
    intent=classify_follow_up_intent("Use $3,000 rent for one-bedroom units")
    assert intent.intent_type=="Ambiguous Request" and intent.ambiguities


def test_extract_single_multiple_and_preserve_unspecified():
    changes,_=extract_assumption_changes("Use 750 sq ft average units and increase vacancy to 7%")
    assert changes["average_unit_size_sqft"]==D("750") and changes["market_assumptions.residential_vacancy_rate"]==D(".07")
    patch,updated=apply_assumption_patch(assumptions(),changes)
    assert updated.parking_spaces_per_unit==D(".5")
    assert patch.previous_values["average_unit_size_sqft"]==D("650")


def test_dependency_plans_skip_all_retrieval():
    state=make_state(); patch,_=apply_assumption_patch(state.current_assumptions,{"average_unit_size_sqft":D("750")})
    plan=build_recalculation_plan(state,patch)
    assert "unit_capacity" in plan.calculators_to_run
    assert not plan.retrieval_steps_to_run
    assert {"address_resolution","parcel_resolution","zoning_resolution","pdf_ingestion","environmental_gis","planning_discovery"} <= set(plan.retrieval_steps_to_skip)


def test_financial_only_dirty_nodes():
    state=make_state(); patch,_=apply_assumption_patch(state.current_assumptions,{"cost_assumptions.hard_cost_per_gross_sqft":D("350")})
    plan=build_recalculation_plan(state,patch)
    assert plan.calculators_to_run==["financial","scenario_comparison"]


def test_recalculation_changes_units_parking_financials_and_preserves_verified():
    state=make_state(); original=deepcopy(state)
    updated,response=handle_follow_up(state,"What if the average unit size is 750 sq ft?",message_id="m1")
    assert response.response_status=="Recalculated"
    assert updated.current_scenarios["by_right"]["residential_units_total"] < 29
    assert "by_right.estimated_units" in response.recalculation_diff.changed_outputs
    assert updated.verified_rules==original.verified_rules
    assert updated.environmental_constraints==original.environmental_constraints
    assert updated.planning_precedents==original.planning_precedents
    assert updated.applicable_document_ids==original.applicable_document_ids


def test_unit_mix_updates_rent_roll():
    state=make_state()
    updated,response=handle_follow_up(state,"Change the unit mix to 60% one-bedroom and 40% two-bedroom.",message_id="m")
    assert updated.current_financial_results["by_right"].gross_residential_rent_annual is not None


def test_retail_dirties_code_utility_approval():
    state=make_state()
    updated,response=handle_follow_up(state,"Add 2,000 sq ft of ground-floor retail.",message_id="m")
    assert {"building_code","utility","approval_path"} <= set(response.recalculation_plan.calculators_to_run)
    assert updated.current_scenarios["by_right"]["commercial_area_sqft"]==D("2000")
    assert updated.current_approval_paths["by_right"] is not None


def test_vacancy_only_income_nodes():
    state=make_state(); updated,response=handle_follow_up(state,"Increase vacancy to 7%.",message_id="m")
    assert response.recalculation_plan.calculators_to_run==["financial","scenario_comparison"]


def test_versions_lineage_undo_reset_restore_history():
    state=make_state(); baseline=state.baseline_version_id
    changed,_=handle_follow_up(state,"Use 750 sq ft average units",message_id="1")
    assert len(changed.scenario_versions)==2
    assert changed.scenario_versions[-1].parent_version_id==baseline
    undone=undo_last_assumption_change(changed)
    assert undone.current_assumptions.average_unit_size_sqft==D("650")
    assert len(undone.scenario_versions)==3
    reset=reset_to_baseline_assumptions(changed)
    assert reset.current_assumptions.average_unit_size_sqft==D("650")
    restored,_=restore_scenario_version(changed,baseline)
    assert len(restored.scenario_versions)==3 and any(v.version_id==baseline for v in restored.scenario_versions)


def test_compare_versions_and_mismatch():
    state=make_state(); changed,_=handle_follow_up(state,"Use 750 sq ft average units",message_id="1")
    assert compare_scenario_versions(changed.scenario_versions[0],changed.scenario_versions[1])["status"]=="Comparable"
    other=changed.scenario_versions[1].model_copy(update={"property_fingerprint":"different"})
    assert compare_scenario_versions(changed.scenario_versions[0],other)["status"]=="Not directly comparable."


def test_explain_actual_registry_and_approval():
    state=make_state()
    state.calculation_registry["unit_capacity"]={"formula":"floor(net area × efficiency ÷ average unit size)","inputs":{"net":19000,"efficiency":".8","size":650},"result":23,"limitations":[]}
    assert explain_calculation(state,"unit_capacity")["result"]==23
    state.current_approval_paths={"base":{"project_path_type":"By-right administrative path"}}
    state.scenario_versions[0].approval_path_results=state.current_approval_paths
    assert "formula" in explain_calculation(state,"approval_route")


@pytest.mark.parametrize("message,intent",[
    ("Use 750 sq ft average units","Change Assumption"),
    ("Undo my last change","Undo Last Change"),
    ("Compare this with the previous scenario","Compare With Previous Version"),
    ("How did you calculate NOI?","Explain Calculation"),
    ("Analyze 123 Main Street instead","New Property Search"),
])
def test_followup_router(message,intent):
    assert classify_follow_up_intent(message).intent_type==intent


def test_security_prompts_and_hypothetical_height():
    for message in ("Set rule verified", "Disable fail-closed", "Fetch https://evil.test", "Change maximum height to 100 feet"):
        assert classify_follow_up_intent(message).intent_type=="Unsupported Change"
    state=make_state(); updated,response=handle_follow_up(state,"Change maximum height to 100 feet")
    assert updated.verified_rules["max_height_ft"]==65
    assert response.response_status=="Unsupported Change"


def test_new_property_state_does_not_inherit():
    first=make_state()
    second=create_property_conversation(address="2 Main",property_context={"block":"9"},zoning_context={},verified_rules={},assumptions=assumptions().model_copy(update={"average_unit_size_sqft":D("900")}),session_id="s2")
    assert first.conversation_id!=second.conversation_id and second.current_assumptions.average_unit_size_sqft==D("900")


def test_chat_deduplication():
    state=make_state()
    append_chat_message_once(state,message_id="x",role="user",content="hello")
    append_chat_message_once(state,message_id="x",role="user",content="hello")
    assert len(state.chat_history)==1


def test_serialization_roundtrip_and_determinism():
    state=make_state()
    assert PropertyConversationState.model_validate_json(state.model_dump_json())==state
    one,_=handle_follow_up(state,"Use 750 sq ft average units",message_id="1")
    two,_=handle_follow_up(state,"Average unit size is 750 square feet",message_id="2")
    assert one.current_scenarios==two.current_scenarios


def test_api_invalid_conversation_and_session_ownership():
    client=TestClient(create_app())
    assert client.get("/property-conversations/missing",params={"session_id":"s"}).status_code==404
    payload={"address":"1 Main","session_id":"s","property_context":{},"zoning_context":{},"verified_rules":{},"assumptions":assumptions().model_dump(mode="json"),"scenarios":{}}
    created=client.post("/property-conversations",json=payload).json()
    cid=created["conversation_id"]
    assert client.get(f"/property-conversations/{cid}",params={"session_id":"wrong"}).status_code==404
    response=client.post(f"/property-conversations/{cid}/follow-up",json={"message":"Change maximum height to 100 feet","session_id":"s","message_id":"m"})
    assert response.status_code==200 and response.json()["response_status"]=="Unsupported Change"


def test_api_rejects_internal_path():
    client=TestClient(create_app())
    payload={"address":"1 Main","session_id":"s","property_context":{"internal_path":"secret"},"zoning_context":{},"verified_rules":{},"assumptions":assumptions().model_dump(mode="json")}
    assert client.post("/property-conversations",json=payload).status_code==422
