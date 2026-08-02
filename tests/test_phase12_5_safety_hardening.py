from __future__ import annotations

import pytest

from src.agent.feasibility_orchestrator import run_feasibility_analysis
from src.agent.regulatory_assertions import build_regulatory_assertions
from src.agent.schemas import AgentRunRequest
from src.agent.tools import AgentTools
from src.calculations.story_limit import select_story_limit
from src.calculations.zoning_calculator import calculate_zoning_envelope
from src.confidence.report_adapter import attach_confidence_to_report_payload
from src.confidence import score_analysis_confidence
from src.calculations.story_limit import (
    MismatchedStoryLimitDeterminationError,
    MissingStoryLimitDeterminationError,
)
from src.schemas.regulatory_assertion import ListSemantics, RegulatoryAssertion
from src.validation import RegulatoryAssertion as PublicRegulatoryAssertion
from src.validation import validate_zoning_analysis
from src.validation.conflicts import (
    NormalizationError,
    detect_source_conflicts,
    normalize_regulatory_value,
)
from tests.test_agent_orchestrator import _dependencies
from tests.phase12_helpers import confidence_inputs


def _assertion(
    value: object,
    document: str,
    *,
    scope: str = "R-1",
    kind: str = "permitted",
    canonical_value: object | None = None,
) -> RegulatoryAssertion:
    return RegulatoryAssertion(
        field_name="permitted_uses",
        raw_value=value,
        canonical_value=canonical_value,
        source_document_id=document,
        source_section_id=f"{document}:1",
        regulatory_scope=scope,
        standard_kind=kind,
        document_status="active",
    )


def _result():
    return run_feasibility_analysis(
        AgentRunRequest(address="1 Test Street"),
        tools=AgentTools(_dependencies([])),
        run_id="phase12-5-safety",
    )


def test_candidate_assertions_are_excluded_from_report_serialization() -> None:
    result = _result()
    assert result.report_payload is not None
    assert result.report_payload.regulatory_assertions == []
    assert "regulatory_assertions" not in result.report_payload.model_dump(mode="json")
    assert "regulatory_assertions" not in result.model_dump(mode="json")["report_payload"]


def test_story_assertion_preserves_complete_selection_basis() -> None:
    assertion = next(item for item in _result().regulatory_assertions if item.field_name == "max_stories")
    basis = assertion.metadata["story_tier_selection_basis"]
    assert assertion.raw_value == 5
    assert basis == {
        "selection_type": "story_tier",
        "selected_tier_index": 0,
        "selected_tier_id": "tier_0",
        "selection_basis": "lot_area_range",
        "site_fact_dependencies": ["lot_area_sq_ft"],
        "site_fact_values": {"lot_area_sq_ft": 6675.0},
        "site_fact_units": {"lot_area_sq_ft": "sq_ft"},
        "source_indexes": [0],
        "assertion_value_origin": "story_limit_tier.max_stories",
        "calculation_status": "calculated",
        "tier_min_lot_area_sq_ft": 1.0,
        "tier_max_lot_area_sq_ft": None,
        "tier_min_inclusive": True,
        "tier_max_inclusive": False,
        "tier_approval_path": "permitted_by_right",
    }


def test_phase11_rechecks_story_tier_site_fact_dependency() -> None:
    result = _result()
    verified = validate_zoning_analysis(result)
    assert "max_stories" in {item.field_name for item in verified.verified_assertions}

    tampered = result.model_copy(deep=True)
    assertion = next(
        item for item in tampered.regulatory_assertions if item.field_name == "max_stories"
    )
    assertion.metadata["story_tier_selection_basis"]["site_fact_values"][
        "lot_area_sq_ft"
    ] = 5100.0
    rejected = validate_zoning_analysis(tampered)
    assert "max_stories" not in {
        item.field_name for item in rejected.verified_assertions
    }


def test_phase11_rejects_story_tier_when_lot_area_provenance_is_missing() -> None:
    result = _result().model_copy(deep=True)
    result.property_record.source_name = ""
    validation = validate_zoning_analysis(result)
    assert "max_stories" not in {
        item.field_name for item in validation.verified_assertions
    }


def test_inconsistent_selected_story_value_cannot_create_assertion() -> None:
    result = _result()
    selection = result.zoning_calculation.story_limit.model_copy(
        deep=True, update={"max_stories": 6}
    )
    assertions = build_regulatory_assertions(
        result.zoning_rules,
        zoning_context=result.zoning_context,
        documents=result.regulatory_documents.documents,
        story_limit_selection=selection,
    )
    assert "max_stories" not in {item.field_name for item in assertions}


def test_list_comparison_is_order_independent_even_for_explicit_canonical_values() -> None:
    assertions = [
        _assertion([], "a", canonical_value=["Retail", "Residential"]),
        _assertion([], "b", canonical_value=[" residential ", "retail"]),
    ]
    conflicts, failures = detect_source_conflicts(assertions)
    assert conflicts == {}
    assert failures == []


def test_ordered_list_comparison_preserves_sequence() -> None:
    first = RegulatoryAssertion(
        field_name="approval_sequence",
        raw_value=["Planning Board", "Council"],
        list_semantics=ListSemantics.ORDERED,
        source_document_id="a",
        source_section_id="a:1",
    )
    second = first.model_copy(
        deep=True,
        update={
            "raw_value": ["Council", "Planning Board"],
            "source_document_id": "b",
            "source_section_id": "b:1",
        },
    )
    conflicts, failures = detect_source_conflicts([first, second])
    assert set(conflicts) == {"approval_sequence"}
    assert failures == []


def test_unknown_list_semantics_fail_closed() -> None:
    with pytest.raises(NormalizationError, match="semantics are unknown"):
        normalize_regulatory_value(
            "unclassified_list", ["a", "b"], list_semantics=ListSemantics.UNKNOWN
        )

    explicit_unknown = _assertion(["Retail"], "unknown").model_copy(
        update={"list_semantics": ListSemantics.UNKNOWN}
    )
    conflicts, failures = detect_source_conflicts([explicit_unknown])
    assert conflicts == {}
    assert failures[0]["field_name"] == "permitted_uses"


def test_set_and_ordered_semantics_are_not_conflated() -> None:
    set_value = _assertion(["Retail", "Office"], "set").model_copy(
        update={"list_semantics": ListSemantics.SET}
    )
    ordered_value = _assertion(["Retail", "Office"], "ordered").model_copy(
        update={"list_semantics": ListSemantics.ORDERED}
    )
    conflicts, failures = detect_source_conflicts([set_value, ordered_value])
    assert set(conflicts) == {"permitted_uses"}
    assert failures == []


def test_list_comparison_handles_structured_items_independent_of_order() -> None:
    first = [{"use": "Retail", "condition": "Ground floor"}, {"use": "Office"}]
    second = [{"use": "office"}, {"condition": "ground floor", "use": "retail"}]
    conflicts, failures = detect_source_conflicts([_assertion(first, "a"), _assertion(second, "b")])
    assert conflicts == {}
    assert failures == []


def test_list_comparison_keeps_scope_and_standard_kind_separate() -> None:
    assertions = [
        _assertion(["Retail"], "a", scope="R-1", kind="permitted"),
        _assertion(["Industrial"], "b", scope="R-2", kind="permitted"),
        _assertion(["Office"], "c", scope="R-1", kind="conditional"),
    ]
    conflicts, failures = detect_source_conflicts(assertions)
    assert conflicts == {}
    assert failures == []


def test_equivalent_scope_and_kind_labels_do_not_bypass_list_conflict_detection() -> None:
    assertions = [
        _assertion(["Retail"], "a", scope="R-1", kind="permitted"),
        _assertion(["Industrial"], "b", scope=" r-1 ", kind=" PERMITTED "),
    ]
    conflicts, failures = detect_source_conflicts(assertions)
    assert set(conflicts) == {"permitted_uses"}
    assert failures == []


def test_public_regulatory_assertion_is_the_canonical_schema_model() -> None:
    assert PublicRegulatoryAssertion is RegulatoryAssertion


def test_development_calculator_requires_independent_story_selection() -> None:
    result = _result()
    with pytest.raises(MissingStoryLimitDeterminationError, match="must be produced before"):
        calculate_zoning_envelope(
            lot_area_sq_ft=result.property_record.lot_area_sqft,
            rules=result.zoning_rules,
            story_limit_selection=None,
        )
    selection = select_story_limit(result.property_record.lot_area_sqft, result.zoning_rules)
    calculated = calculate_zoning_envelope(
        lot_area_sq_ft=result.property_record.lot_area_sqft,
        rules=result.zoning_rules,
        story_limit_selection=selection,
    )
    assert calculated.story_limit == selection

    mismatched = selection.model_copy(update={"lot_area_sq_ft": 5000.0})
    with pytest.raises(MismatchedStoryLimitDeterminationError, match="does not match"):
        calculate_zoning_envelope(
            lot_area_sq_ft=result.property_record.lot_area_sqft,
            rules=result.zoning_rules,
            story_limit_selection=mismatched,
        )


@pytest.mark.parametrize("raw_payload", [{}, {"report_mode": "factual"}])
def test_final_report_entry_rejects_raw_dict(raw_payload: dict[str, object]) -> None:
    with pytest.raises(TypeError, match="ValidatedReportPayload"):
        attach_confidence_to_report_payload(raw_payload, None)


def test_final_report_entry_rejects_phase10_types() -> None:
    phase10 = _result()
    with pytest.raises(TypeError, match="ValidatedReportPayload"):
        attach_confidence_to_report_payload(phase10, None)
    with pytest.raises(TypeError, match="ValidatedReportPayload"):
        attach_confidence_to_report_payload(phase10.report_payload, None)


def test_final_confidence_report_recursively_excludes_internal_numbers() -> None:
    _, validation, payload, _ = confidence_inputs()
    confidence = score_analysis_confidence(validation, payload)
    serialized = attach_confidence_to_report_payload(payload, confidence).model_dump(mode="json")

    forbidden = {"raw_score", "internal_score", "applied_caps", "points_awarded", "max_points"}

    def keys(value: object) -> set[str]:
        if isinstance(value, dict):
            return set(value) | {key for item in value.values() for key in keys(item)}
        if isinstance(value, list):
            return {key for item in value for key in keys(item)}
        return set()

    assert keys(serialized).isdisjoint(forbidden)
