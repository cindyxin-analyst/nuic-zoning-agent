import pytest
from src.skills.router import RuntimeSkillRouter

@pytest.mark.parametrize("question",["What can I build here?","How many stories are allowed?","What is the maximum height?","Is multifamily permitted?","What are the setbacks?","How much parking is required?"])
def test_zoning_routes(question): assert RuntimeSkillRouter().route(question).selected_skill=="zoning-feasibility"

@pytest.mark.parametrize("question",["What approvals do I need?","Will this require a variance?","What is the site plan process?","Does this need historic review?"])
def test_approval_routes(question): assert RuntimeSkillRouter().route(question).selected_skill=="approval-roadmap"

@pytest.mark.parametrize("question",["Give me three development options.","What if I use smaller units?","Compare conservative and maximum by-right scenarios."])
def test_scenario_routes(question): assert RuntimeSkillRouter().route(question).selected_skill=="development-scenario-analysis"

@pytest.mark.parametrize("question",["Generate a feasibility report.","Create an architect brief.","Give me a due-diligence checklist."])
def test_report_routes(question): assert RuntimeSkillRouter().route(question).selected_skill=="feasibility-report"

@pytest.mark.parametrize("question",["Explain what zoning means generally.","Write a Python function.","What is the weather?","Hello."])
def test_negative_routes(question):
    result=RuntimeSkillRouter().route(question); assert result.selected_skill is None and result.routing_basis
