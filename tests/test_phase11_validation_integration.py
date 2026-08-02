from __future__ import annotations

from src.validation import (
    ReportMode,
    ValidationCode,
    ValidationStatus,
    adapt_validation_context,
    build_validated_report_payload,
    validate_zoning_analysis,
)
from tests.phase11_helpers import valid_context


def test_phase10_shaped_mapping_enters_phase11_without_schema_duplication() -> None:
    context = valid_context()
    phase10_payload = {
        "property_record": context.property_record,
        "zoning_context": context.zoning_record,
        "zoning_rules": context.zoning_rules,
        "regulatory_documents": {
            "documents": [
                {
                    "document_id": "jackson_hill_rdp",
                    "title": "Jackson Hill Redevelopment Plan",
                    "document_type": "redevelopment_plan",
                    "applicability_reason": "Primary plan",
                    "registry_source": "data/zoning_registry.json",
                    "local_artifact_path": "storage/extracted/jackson_hill_rdp.json",
                    "source_role": "primary",
                    "status": "active",
                    "legal_status": "adopted",
                    "current_as_of_date": "2026-07-14",
                }
            ]
        },
        "zoning_calculation": context.calculation_result,
        "unit_capacity": None,
    }
    rules = dict(phase10_payload["zoning_rules"])
    rules["source_sections"] = [
        {
            **rules["source_sections"][0],
            "document_id": "jackson_hill_rdp",
        }
    ]
    phase10_payload["zoning_rules"] = rules
    adapted = adapt_validation_context(phase10_payload)
    assert adapted.regulatory_documents[0].version_label == "Amendment 2 - 2024-06-12"
    result = validate_zoning_analysis(phase10_payload)
    assert result.status is ValidationStatus.PASSED
    payload = build_validated_report_payload(phase10_payload, result)
    assert payload.verified_facts["max_stories"] == 5


def test_validation_does_not_mutate_original_analysis() -> None:
    context = valid_context()
    original = context.model_dump(mode="python")
    validate_zoning_analysis(context)
    assert context.model_dump(mode="python") == original


def test_phase10_per_source_assertions_surface_unresolved_conflict() -> None:
    context = valid_context()
    payload = context.model_dump(mode="python")
    payload["per_source_assertions"] = [
        {"field_name": "max_stories", "raw_value": 5, "source_document_id": "plan_a", "source_section_id": "a-12", "document_status": "active", "regulatory_scope": "R-1", "standard_kind": "maximum"},
        {"field_name": "maximum_stories", "raw_value": 6, "source_document_id": "plan_b", "source_section_id": "b-4", "document_status": "active", "regulatory_scope": "R-1", "standard_kind": "maximum"},
    ]
    payload.pop("regulatory_assertions", None)
    result = validate_zoning_analysis(payload)
    assert ValidationCode.MAX_STORIES_CONFLICT in {issue.code for issue in result.issues}
    assert "max_stories" in result.conflict_fields


def test_malformed_phase10_mapping_fails_closed_without_raw_fact_leakage() -> None:
    malformed = {
        "property_record": {"lot_area_sqft": "not-a-number"},
        "zoning_rules": {"max_stories": 99, "max_lot_coverage_pct": 100},
        "zoning_calculation": {"envelope": {"preliminary_gross_envelope_sq_ft": 999999}},
    }
    result = validate_zoning_analysis(malformed)
    payload = build_validated_report_payload(malformed, result)
    assert result.status is ValidationStatus.FAILED
    assert payload.report_mode is ReportMode.VALIDATION_ONLY
    assert "max_stories" not in payload.verified_facts
    assert "preliminary_gross_envelope_sq_ft" not in payload.verified_facts


def test_validation_output_is_deterministic() -> None:
    context = valid_context()
    first = validate_zoning_analysis(context).model_dump(mode="json")
    second = validate_zoning_analysis(context).model_dump(mode="json")
    assert first == second


def test_duplicate_evidence_failures_are_deduplicated() -> None:
    context = valid_context()
    context.zoning_rules["source_sections"] = [
        {"document_id": "official_doc", "chunk_id": "coverage-only", "supporting_text": "Coverage is seventy percent.", "supports": [{"field": "max_lot_coverage_pct"}]},
        {"document_id": "official_doc", "chunk_id": "coverage-only", "supporting_text": "Coverage is seventy percent.", "supports": [{"field": "max_lot_coverage_pct"}]},
    ]
    result = validate_zoning_analysis(context)
    matching = [issue for issue in result.issues if issue.code is ValidationCode.EVIDENCE_TARGET_MISMATCH and issue.field_name == "max_stories"]
    assert len(matching) == 1
