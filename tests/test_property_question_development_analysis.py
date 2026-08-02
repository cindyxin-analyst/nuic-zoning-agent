from src.schemas.development_analysis import DevelopmentAnalysis
import src.unified_property_question as unified


def _analysis():
    calculation = {
        "name": "Unknown",
        "status": "not_calculable",
        "explanation": "Missing verified dependencies.",
        "confidence": "low",
    }
    return DevelopmentAnalysis(
        analysis_status="blocked",
        property_summary={
            "input_address": "x", "normalized_address": "x", "parcel_verified": False
        },
        applicable_zoning={
            "base_zoning": "Unknown",
            "redevelopment_plan": "None identified based on available records",
            "historic_district": "Unknown",
            "overlay": "Unknown",
        },
        potential_development=[],
        development_standards=[],
        calculations={
            "maximum_footprint": calculation,
            "gross_envelope": calculation,
            "estimated_unit_capacity": calculation,
        },
        risks=["Review required."],
        missing_information=["Verified rules"],
        sources=[],
        overall_confidence="low",
        disclaimer="Preliminary.",
    )


def test_manual_broad_intents_and_narrow_question_isolation():
    broad = (
        "What can I build?",
        "What can be built on this property?",
        "What is the development potential?",
        "Give me a development analysis.",
        "Show the preliminary development envelope.",
        "What are my development options?",
    )
    narrow = (
        "How many stories are allowed?",
        "What is the maximum height?",
        "Are there parking requirements?",
        "What uses are permitted?",
        "What is the rear setback?",
        "Is a variance required?",
    )
    assert all(
        unified.classify_property_question_intent(item) == "development_analysis"
        for item in broad
    )
    assert all(
        unified.classify_property_question_intent(item) == "general_property_qa"
        for item in narrow
    )


def test_explicit_quick_action_override_wins_and_returns_structured_mode(monkeypatch):
    monkeypatch.setattr(unified, "generate_development_analysis", lambda _address: _analysis())
    response = unified.answer_unified_property_question(
        address="x",
        question="narrow wording does not matter",
        intent_override="development_analysis",
        zoning_context={
            "location": {"input_address": "x", "matched_address": "x"},
            "base_zoning": {"zone": "R-1"},
            "redevelopment_plan": {
                "plan": "Journal Square 2060 Redevelopment Plan",
                "internal_zone": "Zone 3",
            },
            "overlays": [],
            "warnings": [],
        },
    )
    assert response.response_type == "development_analysis"
    assert response.answer is None
    assert response.development_analysis.analysis_title == "Preliminary Development Analysis"
    assert response.general_property_qa is None
