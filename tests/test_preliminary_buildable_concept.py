import pytest

from src.buildable_calculations import (
    CalculationResult, evaluate_deliverability_gate,
)
from src.evidence_retrieval import ResolutionStatus, Topic
from src.evidence_validation import RuleFinding, SourceCitation
from src.preliminary_buildable_concept import (
    DevelopmentProposal, SiteFactBundle, build_preliminary_concept,
)


def _citation():
    return SourceCitation(
        source_id="s", document_id="plan", document_title="Plan",
        source_type="native_pdf", section_path=["Zone 1"],
        pdf_page_number=12, table_title="Table 1.1",
        excerpt="Maximum five stories.",
    )


def _finding(topic, value, status=ResolutionStatus.VERIFIED, dependencies=None):
    return RuleFinding(
        topic=topic, status=status, value=value, normalized_value=value,
        applicable_zone="Zone 1", controlling_document_id="plan",
        citations=[_citation()], extraction_method="table", confidence=0.99,
        dependencies=dependencies or [],
    )


def _gate():
    return evaluate_deliverability_gate(
        controlling_zoning_verified=True, current_document_verified=True,
        parcel_geometry_verified=True, use_resolved=True, height_resolved=True,
        setbacks_resolved=True, parking_resolved=True,
        historic_overlay_resolved=True, flood_environment_checked=True,
        calculations_reproducible=True, blocking_conflicts=[],
    )


def test_feature_flag_defaults_closed(monkeypatch):
    monkeypatch.delenv("NUIC_ENABLE_BUILDABLE_CONCEPT_V1", raising=False)
    with pytest.raises(RuntimeError):
        build_preliminary_concept(
            proposal=DevelopmentProposal(project_type="housing",
                new_construction_or_renovation="new"),
            site_facts=SiteFactBundle(), verified_findings=[],
            calculations=[], deliverability_gate=_gate(),
        )


def test_three_options_keep_bonus_conditional():
    calculations = [
        CalculationResult(
            calculation_type="buildable_footprint", formula="phase8/16",
            inputs={}, input_sources={"phase": "8/16"}, output=3000,
            unit="sqft", reproducible=True,
        ),
        CalculationResult(
            calculation_type="gross_envelope", formula="sum plates",
            inputs={}, input_sources={"phase": "16"}, output=15000,
            unit="sqft", reproducible=True,
        ),
    ]
    result = build_preliminary_concept(
        proposal=DevelopmentProposal(
            project_type="housing", new_construction_or_renovation="new",
            intended_uses=["Residential"], desired_stories=6,
        ),
        site_facts=SiteFactBundle(phase16_verification_status="verified"),
        verified_findings=[
            _finding(Topic.MAX_STORIES, 5),
            _finding(Topic.MAX_HEIGHT, 60),
            _finding(Topic.TRANSIT_BONUS, 1, ResolutionStatus.CONDITIONAL,
                     dependencies=["verified_transit_distance"]),
        ],
        calculations=calculations,
        deliverability_gate=_gate(),
        feature_enabled=True,
    )
    assert [item.option_type for item in result.options] == [
        "conservative_by_right", "maximum_verified_envelope",
        "conditional_approval_dependent",
    ]
    assert result.options[0].applied_bonuses == []
    assert result.options[1].applied_bonuses == []
    assert result.options[2].applied_bonuses == ["transit_bonus"]
    assert "guaranteed permit" in result.disclaimer
