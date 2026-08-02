from __future__ import annotations

from src.validation import (
    RegulatoryAssertion,
    ReportMode,
    ValidationCode,
    build_validated_report_payload,
    validate_zoning_analysis,
)
from src.validation.dependencies import resolve_verified_derived_fields
from tests.phase11_helpers import valid_context


def _context_with_unit_estimate():
    context = valid_context()
    context.unit_estimate = {
        "estimate": {
            "preliminary_gross_envelope_sq_ft": 17500.0,
            "planning_efficiency_pct": 80.0,
            "average_unit_size_sq_ft": 700.0,
            "raw_estimated_unit_capacity": 20.0,
            "preliminary_unit_planning_estimate": 20,
            "formula": "gross * efficiency / 100 / average unit size",
        }
    }
    return context


def _coverage_only_evidence(context):
    context.zoning_rules = {
        "max_stories": 5,
        "max_lot_coverage_pct": 70.0,
        "source_sections": [
            {
                "document_id": "official_doc",
                "chunk_id": "coverage",
                "page_number": 12,
                "supporting_text": "Coverage is seventy percent.",
                "supports": [{"field": "max_lot_coverage_pct"}],
            }
        ],
    }


def test_unverified_stories_invalidates_gross_envelope() -> None:
    context = valid_context()
    _coverage_only_evidence(context)
    result = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, result)
    assert "max_stories" not in payload.verified_facts
    assert "preliminary_gross_envelope_sq_ft" not in payload.verified_facts
    assert "preliminary_gross_envelope_sq_ft" in payload.unverified_fields


def test_unverified_stories_invalidates_unit_estimate() -> None:
    context = _context_with_unit_estimate()
    _coverage_only_evidence(context)
    result = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, result)
    assert "preliminary_unit_planning_estimate" not in payload.verified_facts
    assert "preliminary_unit_planning_estimate" in payload.unverified_fields


def test_unverified_coverage_invalidates_footprint() -> None:
    context = valid_context()
    context.zoning_rules = {
        "max_stories": 5,
        "max_lot_coverage_pct": 70.0,
        "source_sections": [
            {
                "document_id": "official_doc",
                "chunk_id": "stories",
                "page_number": 12,
                "supporting_text": "Five stories.",
                "supports": [{"field": "max_stories"}],
            }
        ],
    }
    result = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, result)
    assert "coverage_limited_footprint_sq_ft" not in payload.verified_facts
    assert "coverage_limited_footprint_sq_ft" in payload.unverified_fields


def test_conflicting_stories_invalidates_gross_envelope() -> None:
    context = valid_context()
    context.regulatory_assertions = [
        RegulatoryAssertion(
            field_name="max_stories",
            raw_value=5,
            source_document_id="doc-a",
            source_section_id="a",
            document_status="active",
            regulatory_scope="R-1",
        ),
        RegulatoryAssertion(
            field_name="max_stories",
            raw_value=6,
            source_document_id="doc-b",
            source_section_id="b",
            document_status="active",
            regulatory_scope="R-1",
        ),
    ]
    result = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, result)
    assert "max_stories" in result.conflict_fields
    assert "preliminary_gross_envelope_sq_ft" not in payload.verified_facts


def test_dependency_cycle_fails_closed() -> None:
    resolved, issues = resolve_verified_derived_fields(
        candidate_fields={"a", "b"},
        verified_fields=set(),
        dependencies={"a": {"b"}, "b": {"a"}},
    )
    assert resolved == set()
    assert any(issue.code is ValidationCode.DERIVED_FIELD_DEPENDENCY_CYCLE for issue in issues)


def test_failed_payload_uses_validation_only_mode_without_raw_values() -> None:
    context = _context_with_unit_estimate()
    _coverage_only_evidence(context)
    result = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, result)
    assert payload.report_mode is ReportMode.VALIDATION_ONLY
    assert payload.report_generation_allowed is False
    assert "zoning_calculation" not in payload.verified_facts
    assert "unit_capacity" not in payload.verified_facts
    assert all("unverified_value" not in issue.metadata for issue in payload.validation_issues)
