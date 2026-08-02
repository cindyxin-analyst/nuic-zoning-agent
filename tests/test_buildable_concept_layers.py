import pytest

from src.buildable_calculations import CalculationResult
from src.buildable_concept_layers import (
    GeometryEnvelope, ValueProvenance,
    build_enhanced_deliverability_gate, enforce_calculation_provenance,
    validate_option_provenance,
)


def test_three_layers_keep_unverified_geometry_closed():
    with pytest.raises(ValueError, match="Phase 16"):
        GeometryEnvelope(
            phase16_status="unresolved",
            footprint_sqft=5000,
        )


def test_unverified_bonus_is_forbidden_from_option_a_and_b():
    provenance = ValueProvenance(
        value=6, unit="stories", basis=["transit_bonus"],
        citation_ids=["c1"], finding_ids=["f1"], verified=False,
    )
    for option in ("conservative_by_right", "maximum_verified_envelope"):
        errors = validate_option_provenance(option, {"max_stories": provenance})
        assert "max_stories:unverified" in errors
        assert "max_stories:conditional_rule_forbidden" in errors
    assert validate_option_provenance(
        "conditional_approval_dependent", {"max_stories": provenance}
    ) == []


def test_stale_input_removes_false_precision():
    result = CalculationResult(
        calculation_id="calc-footprint-v1",
        calculation_type="buildable_footprint", formula="lot * coverage",
        inputs={"lot": 4592, "coverage": 0.7},
        input_sources={"lot": "parcel", "coverage": "finding"},
        output=3214.4, unit="sqft", reproducible=True,
        critical_input_statuses={"lot": "verified", "coverage": "stale"},
    )
    hardened = enforce_calculation_provenance(result)
    assert hardened.output is None
    assert hardened.reproducible is False


def test_enhanced_gate_controls_language():
    gate = build_enhanced_deliverability_gate(
        parcel_geometry_verified=True,
        critical_rules_verified=True,
        setbacks_resolved=True,
        source_currency_verified=True,
        calculations_reproducible=True,
    )
    assert gate.status.value == "verified_preliminary"
    assert gate.legal_reliance_allowed is False
    assert gate.municipal_confirmation_required is True
    assert "preliminary" in gate.permitted_language

    conflict = build_enhanced_deliverability_gate(
        parcel_geometry_verified=True,
        critical_rules_verified=False,
        setbacks_resolved=False,
        source_currency_verified=False,
        calculations_reproducible=False,
        blocking_conflicts=["two adopted tables"],
    )
    assert conflict.status.value == "conflicting_sources"
    assert "conflict" in conflict.permitted_language
