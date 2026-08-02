from __future__ import annotations

from src.confidence import ConfidenceComponentCode, ConfidenceLevel, score_analysis_confidence
from src.validation import build_validated_report_payload, validate_zoning_analysis
from tests.phase11_helpers import valid_context
from tests.phase12_helpers import confidence_inputs


def _component(result, code):
    return next(item for item in result.components if item.code is code)


def test_local_base_zoning_fixture_flows_from_phase11_to_phase12() -> None:
    context, validation, payload, assertions = confidence_inputs(use=False, parking=False)
    assert context.zoning_record.base_zone == "R-1"
    result = score_analysis_confidence(validation, payload)
    assert result.level is ConfidenceLevel.MEDIUM
    assert _component(result, ConfidenceComponentCode.USE_RULE_SUPPORTED).points_awarded == 0


def test_local_redevelopment_fixture_flows_from_phase11_to_phase12() -> None:
    context = valid_context()
    context.zoning_record = {"redevelopment_plan": "Jackson Hill Redevelopment Plan", "subdistrict": "Zone 3"}
    _, _, _, assertions = confidence_inputs()
    context.regulatory_assertions = [item.model_copy(deep=True) for item in assertions]
    validation = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, validation)
    result = score_analysis_confidence(validation, payload)
    assert _component(result, ConfidenceComponentCode.ZONING_MATCH).points_awarded == 20
    assert result.level is ConfidenceLevel.HIGH


def test_phase10_shaped_input_never_scores_raw_unverified_stories() -> None:
    context = valid_context()
    phase10 = {
        "property_record": context.property_record,
        "zoning_context": context.zoning_record,
        "zoning_rules": {"max_stories": 99, "max_lot_coverage_pct": 70, "source_sections": []},
        "regulatory_documents": {"documents": [item.model_dump() for item in context.regulatory_documents]},
        "zoning_calculation": context.calculation_result,
    }
    validation = validate_zoning_analysis(phase10)
    payload = build_validated_report_payload(phase10, validation)
    result = score_analysis_confidence(validation, payload)
    assert _component(result, ConfidenceComponentCode.HEIGHT_RULE_SUPPORTED).points_awarded == 0
    assert result.level is ConfidenceLevel.LOW


def test_phase10_multiple_source_conflict_reaches_confidence_cap() -> None:
    context = valid_context()
    phase10 = context.model_dump(mode="python")
    phase10["per_source_assertions"] = [
        {"field_name": "max_stories", "raw_value": 5, "source_document_id": "a", "document_status": "active", "regulatory_scope": "R-1", "standard_kind": "maximum"},
        {"field_name": "max_stories", "raw_value": 6, "source_document_id": "b", "document_status": "active", "regulatory_scope": "R-1", "standard_kind": "maximum"},
    ]
    phase10.pop("regulatory_assertions", None)
    validation = validate_zoning_analysis(phase10)
    payload = build_validated_report_payload(phase10, validation)
    result = score_analysis_confidence(validation, payload)
    assert "max_stories" in validation.conflict_fields
    assert result.level is ConfidenceLevel.LOW
    assert any("conflict" in reason.casefold() for reason in result.applied_caps)
