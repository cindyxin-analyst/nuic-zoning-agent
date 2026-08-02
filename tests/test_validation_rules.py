from __future__ import annotations

import pytest

from src.validation import (
    RegulatoryDocumentContext,
    ValidationCode,
    ValidationStatus,
    validate_zoning_analysis,
)
from src.validation.rules import validate_lot_area
from tests.phase11_helpers import copied_context, valid_context


def codes(result: object) -> set[ValidationCode]:
    return {issue.code for issue in result.issues}  # type: ignore[attr-defined]


def test_complete_valid_result_passes() -> None:
    result = validate_zoning_analysis(valid_context())
    assert result.status is ValidationStatus.PASSED
    assert result.report_generation_allowed is True
    assert result.issues == []


def test_parcel_missing_fails() -> None:
    result = validate_zoning_analysis(copied_context(property_record=None))
    assert ValidationCode.PARCEL_NOT_FOUND in codes(result)
    assert result.status is ValidationStatus.FAILED


@pytest.mark.parametrize(
    ("lot_area", "expected"),
    [(None, ValidationCode.LOT_AREA_MISSING), (0, ValidationCode.LOT_AREA_INVALID), (-100, ValidationCode.LOT_AREA_INVALID)],
)
def test_lot_area_missing_or_invalid(lot_area: float | None, expected: ValidationCode) -> None:
    context = valid_context()
    context.property_record.lot_area_sqft = lot_area  # type: ignore[union-attr]
    result = validate_zoning_analysis(context)
    assert expected in codes(result)
    assert result.status is ValidationStatus.FAILED


def test_lot_area_source_missing_is_nonblocking_warning() -> None:
    context = valid_context()
    parcel = context.property_record.model_dump()  # type: ignore[union-attr]
    parcel["source_name"] = ""
    check = validate_lot_area(copied_context(property_record=parcel))
    assert check.blocking is False
    assert check.issues[0].code is ValidationCode.LOT_AREA_SOURCE_MISSING


def test_secondary_document_missing_date_is_nonblocking_warning() -> None:
    context = valid_context()
    context.regulatory_documents.append(
        RegulatoryDocumentContext(
            document_id="supporting_doc",
            title="Supporting Ordinance",
            document_type="supplemental_ordinance",
            source_role="supplemental",
            official=True,
            registry_source="fixture",
            status="active",
            legal_status="adopted",
        )
    )
    result = validate_zoning_analysis(context)
    assert result.status is ValidationStatus.PASSED_WITH_WARNINGS
    assert result.report_generation_allowed is True
    assert result.warning_count == 1


def test_zoning_primary_document_and_effective_date_failures() -> None:
    missing_zoning = validate_zoning_analysis(copied_context(zoning_record={}))
    assert ValidationCode.ZONING_NOT_IDENTIFIED in codes(missing_zoning)
    missing_document = validate_zoning_analysis(copied_context(regulatory_documents=[]))
    assert ValidationCode.PRIMARY_DOCUMENT_MISSING in codes(missing_document)
    context = valid_context()
    context.regulatory_documents[0].effective_date = None
    context.regulatory_documents[0].version_label = None
    missing_date = validate_zoning_analysis(context)
    assert ValidationCode.DOCUMENT_EFFECTIVE_DATE_MISSING in codes(missing_date)


def test_active_status_and_version_label_do_not_substitute_for_a_date() -> None:
    context = valid_context()
    document = context.regulatory_documents[0]
    document.effective_date = None
    document.version_label = "Active consolidated edition"
    document.status = "active"
    document.legal_status = "adopted"
    result = validate_zoning_analysis(context)
    assert ValidationCode.DOCUMENT_EFFECTIVE_DATE_MISSING in codes(result)


def test_ingestion_date_does_not_substitute_for_a_regulatory_date() -> None:
    context = valid_context()
    document = context.regulatory_documents[0]
    document.effective_date = None
    document.ingestion_date = "2026-07-20"
    result = validate_zoning_analysis(context)
    assert ValidationCode.DOCUMENT_EFFECTIVE_DATE_MISSING in codes(result)


def test_explicit_current_as_of_date_is_accepted_and_recorded() -> None:
    context = valid_context()
    document = context.regulatory_documents[0]
    document.effective_date = None
    document.current_as_of_date = "2026-07-14"
    result = validate_zoning_analysis(context)
    check = next(item for item in result.checks if item.name == "document_effective_date_known")
    assert check.passed is True
    assert check.metadata["accepted_date_fields"] == {"official_doc": "current_as_of_date"}


def test_replan_flag_without_resolved_plan_is_not_complete_zoning() -> None:
    context = valid_context()
    context.zoning_record = {
        "base_zone": "R-1",
        "redevelopment_plan": None,
        "warnings": ["Base zoning layer indicates REPLAN=Yes, but no redevelopment plan polygon was found."],
    }
    result = validate_zoning_analysis(context)
    assert ValidationCode.ZONING_NOT_IDENTIFIED in codes(result)


def test_max_stories_value_without_evidence_is_critical() -> None:
    context = valid_context()
    context.zoning_rules = {
        "max_stories": 5,
        "max_lot_coverage_pct": 70.0,
        "source_sections": [],
    }
    result = validate_zoning_analysis(context)
    assert ValidationCode.MAX_STORIES_EVIDENCE_MISSING in codes(result)
    assert "max_stories" in result.unverified_fields
    assert result.report_generation_allowed is False


def test_coverage_value_without_evidence_is_critical() -> None:
    context = valid_context()
    rules = dict(context.zoning_rules)
    rules["source_sections"] = [
        {
            "document_id": "official_doc",
            "chunk_id": "stories",
            "supporting_text": "Five stories.",
            "supports": [{"field": "max_stories"}],
        }
    ]
    context.zoning_rules = rules
    result = validate_zoning_analysis(context)
    assert ValidationCode.COVERAGE_EVIDENCE_MISSING in codes(result)


def test_calculation_reproducibility_and_mismatch() -> None:
    assert validate_zoning_analysis(valid_context()).status is ValidationStatus.PASSED
    context = valid_context()
    context.calculation_result["envelope"]["coverage_limited_footprint_sq_ft"] = 4000  # type: ignore[index]
    result = validate_zoning_analysis(context)
    assert ValidationCode.CALCULATION_OUTPUT_MISMATCH in codes(result)


def test_calculation_formula_and_inputs_are_required() -> None:
    context = valid_context()
    context.calculation_result = {
        "reported_footprint_sqft": 3500,
        "formula": None,
    }
    result = validate_zoning_analysis(context)
    assert ValidationCode.CALCULATION_INPUT_MISSING in codes(result)
    assert ValidationCode.CALCULATION_FORMULA_MISSING in codes(result)


def test_configurable_critical_rule_is_required_with_evidence() -> None:
    context = valid_context()
    rules = dict(context.zoning_rules)
    rules["min_rear_setback_ft"] = None
    context.zoning_rules = rules
    result = validate_zoning_analysis(
        context,
        critical_rule_fields={"max_stories", "max_lot_coverage_pct", "min_rear_setback_ft"},
    )
    assert ValidationCode.CRITICAL_RULE_MISSING in codes(result)
    assert "min_rear_setback_ft" in result.missing_critical_fields
