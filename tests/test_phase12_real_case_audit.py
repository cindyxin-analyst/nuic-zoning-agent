from __future__ import annotations

from copy import deepcopy

from src.confidence import ConfidenceLevel
from src.confidence.audit import audit_real_confidence_case, load_real_confidence_audit_cases


LEVEL_ORDER = {ConfidenceLevel.LOW: 0, ConfidenceLevel.MEDIUM: 1, ConfidenceLevel.HIGH: 2}


def _case(case_id: str):
    return next(case for case in load_real_confidence_audit_cases() if case.case_id == case_id)


def _assert_case(case_id: str) -> None:
    case = _case(case_id)
    before = deepcopy(case.model_dump(mode="python"))
    result = audit_real_confidence_case(case)
    assert result.validation_status
    assert result.report_mode
    assert result.envelope_result.components
    assert result.full_feasibility_result.components
    assert result.envelope_result.user_confidence.scope_label == "Development envelope"
    assert result.full_feasibility_result.user_confidence.scope_label == "Full zoning feasibility"
    for profile in (result.envelope_result, result.full_feasibility_result):
        public = profile.user_confidence.model_dump()
        assert "raw_score" not in public
        assert "internal_score" not in public
    assert result.assertion_coverage_by_field == dict(sorted(result.assertion_coverage_by_field.items()))
    assert LEVEL_ORDER[result.full_feasibility_result.user_confidence.level] <= LEVEL_ORDER[result.envelope_result.user_confidence.level]
    assert case.model_dump(mode="python") == before
    assert result.model_dump_json()


def test_r1_case_runs_through_phase11_and_phase12() -> None:
    _assert_case("r1_base_zoning")


def test_jackson_hill_case_runs_through_phase11_and_phase12() -> None:
    _assert_case("jackson_hill")


def test_journal_square_case_runs_through_phase11_and_phase12() -> None:
    _assert_case("journal_square")


def test_real_case_audit_is_deterministic() -> None:
    first = [audit_real_confidence_case(case).model_dump() for case in load_real_confidence_audit_cases()]
    second = [audit_real_confidence_case(case).model_dump() for case in load_real_confidence_audit_cases()]
    assert first == second


def test_jackson_hill_adapter_gap_is_fixed_without_removing_other_caps() -> None:
    result = audit_real_confidence_case(_case("jackson_hill"))
    assert result.verified_assertion_fields == ["permitted_uses"]
    assert result.assertion_coverage_by_field["permitted_uses"] == "complete"
    assert any("Adapter gap fixed" in finding for finding in result.audit_findings)
    assert result.envelope_result.user_confidence.level is ConfidenceLevel.LOW


def test_other_local_cases_are_classified_as_data_gaps() -> None:
    for case_id in ("r1_base_zoning", "journal_square"):
        result = audit_real_confidence_case(_case(case_id))
        assert any("Genuine data gap" in finding for finding in result.audit_findings)
