from __future__ import annotations

from src.evidence_concept_integration import get_last_evidence_concept_audit
from src.schemas.development_analysis import (
    DevelopmentAnalysis, DevelopmentFinding, DevelopmentSource,
)
from tests.test_property_question_development_analysis import _analysis


def test_feature_off_preserves_legacy_path(monkeypatch):
    import src.unified_property_question as unified

    monkeypatch.delenv("NUIC_ENABLE_BUILDABLE_CONCEPT_V1", raising=False)
    monkeypatch.setattr(
        unified, "resolve_property_zoning",
        lambda _address: (
            object(),
            type("Z", (), {"redevelopment_plan": "Plan", "base_zoning": None})(),
        ),
    )
    monkeypatch.setattr(
        unified, "determine_regulatory_route",
        lambda _record: type("R", (), {
            "route_type": unified.RegulatoryRoute.REDEVELOPMENT_PLAN,
            "reason": "rdp",
        })(),
    )
    monkeypatch.setattr(unified, "generate_development_analysis", lambda _address: _analysis())
    response = unified.answer_unified_property_question(
        address="Fixture address", question="What can I build here?"
    )
    assert response.response_type == "development_analysis"
    assert get_last_evidence_concept_audit() is None


def test_feature_on_runs_real_planner_matrix_and_gate(monkeypatch):
    import src.unified_property_question as unified

    monkeypatch.setenv("NUIC_ENABLE_BUILDABLE_CONCEPT_V1", "1")
    monkeypatch.setattr(
        unified, "resolve_property_zoning",
        lambda _address: (
            object(),
            type("Z", (), {"redevelopment_plan": "Plan", "base_zoning": None})(),
        ),
    )
    monkeypatch.setattr(
        unified, "determine_regulatory_route",
        lambda _record: type("R", (), {
            "route_type": unified.RegulatoryRoute.REDEVELOPMENT_PLAN,
            "reason": "rdp",
        })(),
    )
    analysis = _analysis().model_copy(update={
        "potential_development": [DevelopmentFinding(
            category="permitted_use",
            finding="Residential use is permitted.",
            status="permitted",
            confidence="high",
            source_ids=["plan-p12"],
        )],
        "sources": [DevelopmentSource(
            source_id="plan-p12",
            document_id="plan",
            document="Plan",
            section="Bulk standards",
            page=12,
            excerpt="Maximum building height is five stories.",
        )]
    })
    monkeypatch.setattr(unified, "generate_development_analysis", lambda _address: analysis)
    response = unified.answer_unified_property_question(
        address="Fixture address", question="What can I build here?"
    )
    audit = get_last_evidence_concept_audit()
    assert response.response_type == "development_analysis"
    assert audit is not None
    assert audit.engine_version == "evidence-concept-v1"
    assert audit.question_plan_used
    assert audit.source_document_ingestion_used
    assert audit.evidence_matrix_created
    assert audit.claim_validator_used
    assert audit.phase_11_validation_used
    assert audit.deliverability_gate_used
    assert audit.legacy_answer_path_used is False
    assert "engine_version" not in response.model_dump(mode="json")


def test_shadow_engine_failure_cannot_change_public_answer(monkeypatch):
    import src.unified_property_question as unified
    from src.evidence_shadow import get_last_shadow_difference

    monkeypatch.delenv("NUIC_ENABLE_BUILDABLE_CONCEPT_V1", raising=False)
    monkeypatch.setenv("NUIC_ENABLE_EVIDENCE_SHADOW_MODE", "1")
    monkeypatch.setattr(
        unified, "resolve_property_zoning",
        lambda _address: (
            object(),
            type("Z", (), {"redevelopment_plan": "Plan", "base_zoning": None})(),
        ),
    )
    monkeypatch.setattr(
        unified, "determine_regulatory_route",
        lambda _record: type("R", (), {
            "route_type": unified.RegulatoryRoute.REDEVELOPMENT_PLAN,
            "reason": "rdp",
        })(),
    )
    analysis = _analysis()
    monkeypatch.setattr(unified, "generate_development_analysis", lambda _address: analysis)
    monkeypatch.setattr(
        unified, "run_evidence_concept_pipeline",
        lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("shadow failure")),
    )
    response = unified.answer_unified_property_question(
        address="Fixture", question="What can I build here?"
    )
    assert response.development_analysis == analysis
    shadow = get_last_shadow_difference()
    assert shadow is not None
    assert shadow.new_status == "error"
    assert "shadow failure" in shadow.new_engine_error
    assert "new_engine_error" not in response.model_dump(mode="json")
