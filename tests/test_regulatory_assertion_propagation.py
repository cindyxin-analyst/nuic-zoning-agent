from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from src.agent.feasibility_orchestrator import run_feasibility_analysis
from src.agent.regulatory_assertions import (
    build_assertions_from_structured_answer,
    build_regulatory_assertions,
)
from src.agent.schemas import AgentRunRequest, RegulatoryDocumentReference
from src.agent.tools import AgentTools
from src.confidence import ConfidenceComponentCode, score_analysis_confidence
from src.confidence.audit import load_real_confidence_audit_cases
from src.schemas.property import ZoningRecord
from src.schemas.regulatory_assertion import RegulatoryAssertion as SharedAssertion
from src.schemas.structured_zoning_answer import StructuredZoningAnswer
from src.validation import RegulatoryAssertion, build_validated_report_payload, validate_zoning_analysis
from tests.test_agent_orchestrator import _dependencies
from tests.test_zoning_rules import make_rules


ROOT = Path(__file__).resolve().parents[1]


def _document() -> RegulatoryDocumentReference:
    return RegulatoryDocumentReference(
        document_id="doc-1",
        title="Official Zoning Code",
        document_type="zoning_ordinance",
        applicability_reason="Primary code",
        source_role="primary",
        status="active",
    )


def _zoning() -> ZoningRecord:
    return ZoningRecord(base_zone="R-1", source_names=["Local fixture"])


def _jackson_answer() -> StructuredZoningAnswer:
    path = ROOT / "evidence/case_B/phase7/structured_zoning_answer.json"
    return StructuredZoningAnswer.model_validate(json.loads(path.read_text(encoding="utf-8")))


def _points(result, code: ConfidenceComponentCode) -> int:
    return next(item.points_awarded for item in result.components if item.code is code)


def test_validation_public_assertion_reuses_shared_schema() -> None:
    assert RegulatoryAssertion is SharedAssertion


def test_zoning_rules_targets_become_field_specific_assertions() -> None:
    assertions = build_regulatory_assertions(make_rules(), zoning_context=_zoning(), documents=[_document()])
    assert len(assertions) == 1
    assert assertions[0].field_name == "permitted_uses"
    assert assertions[0].raw_value == ["Retail sales"]


def test_zoning_rules_assertion_preserves_locator_and_quote() -> None:
    assertion = build_regulatory_assertions(make_rules(), zoning_context=_zoning(), documents=[_document()])[0]
    assert assertion.source_document_id == "doc-1"
    assert assertion.source_section_id == assertion.source_chunk_id == "chunk-1"
    assert assertion.page_number == 12
    assert assertion.section_title == "Permitted Uses"
    assert assertion.quoted_text == "Retail sales are permitted by right in the district."


def test_phase7_found_use_values_are_aggregated_per_citation() -> None:
    assertions = build_assertions_from_structured_answer(_jackson_answer())
    assert len(assertions) == 1
    assertion = assertions[0]
    assert assertion.field_name == "permitted_uses"
    assert len(assertion.raw_value) == 17
    assert assertion.source_document_id == "jackson_hill_rdp"
    assert assertion.source_chunk_id == "jackson_hill_rdp:0009"


def test_phase7_not_found_coverage_does_not_create_assertion() -> None:
    fields = {item.field_name for item in build_assertions_from_structured_answer(_jackson_answer())}
    assert "max_lot_coverage_pct" not in fields


def test_structured_answer_adapter_is_deterministic_and_non_mutating() -> None:
    answer = _jackson_answer()
    before = answer.model_dump(mode="python")
    first = [item.model_dump() for item in build_assertions_from_structured_answer(answer)]
    second = [item.model_dump() for item in build_assertions_from_structured_answer(answer)]
    assert first == second
    assert answer.model_dump(mode="python") == before


def test_phase10_orchestrator_keeps_assertions_internal_to_analysis_result() -> None:
    result = run_feasibility_analysis(
        AgentRunRequest(address="1 Test Street"),
        tools=AgentTools(_dependencies([])),
        run_id="assertion-run",
    )
    assert {item.field_name for item in result.regulatory_assertions} == {"max_stories", "max_lot_coverage_pct"}
    assert result.report_payload is not None
    assert result.report_payload.regulatory_assertions == []
    serialized = result.model_dump(mode="json")
    assert "regulatory_assertions" in serialized
    assert "regulatory_assertions" not in serialized["report_payload"]


def test_phase11_typed_adapter_consumes_phase10_assertions() -> None:
    result = run_feasibility_analysis(
        AgentRunRequest(address="1 Test Street"),
        tools=AgentTools(_dependencies([])),
        run_id="assertion-validation",
    )
    validation = validate_zoning_analysis(result)
    assert {item.field_name for item in validation.verified_assertions} >= {"max_stories", "max_lot_coverage_pct"}


def test_jackson_local_phase10_now_yields_verified_use_assertion() -> None:
    case = next(item for item in load_real_confidence_audit_cases() if item.case_id == "jackson_hill")
    validation = validate_zoning_analysis(case.phase10_input)
    assert "permitted_uses" in {item.field_name for item in validation.verified_assertions}
    assert validation.assertion_coverage_by_field["permitted_uses"] == "complete"


def test_jackson_verified_use_reaches_confidence_without_changing_hard_caps() -> None:
    case = next(item for item in load_real_confidence_audit_cases() if item.case_id == "jackson_hill")
    validation = validate_zoning_analysis(case.phase10_input)
    payload = build_validated_report_payload(case.phase10_input, validation)
    confidence = score_analysis_confidence(validation, payload)
    assert _points(confidence, ConfidenceComponentCode.USE_RULE_SUPPORTED) == 10
    assert confidence.display_label == "Low"


def test_local_phase10_input_is_not_mutated_by_assertion_validation() -> None:
    case = next(item for item in load_real_confidence_audit_cases() if item.case_id == "jackson_hill")
    before = deepcopy(case.phase10_input)
    validate_zoning_analysis(case.phase10_input)
    assert case.phase10_input == before
