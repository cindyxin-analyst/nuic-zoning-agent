from __future__ import annotations

from copy import deepcopy

from src.schemas.property import PropertyRecord, ZoningRecord
from src.validation import (
    RegulatoryAssertion,
    RegulatoryDocumentContext,
    ValidationContext,
    build_validated_report_payload,
    validate_zoning_analysis,
)


def _valid_context() -> ValidationContext:
    return ValidationContext(
        property_record=PropertyRecord(
            normalized_address="1 Validation Ave, Jersey City, NJ",
            latitude=40.72,
            longitude=-74.05,
            block="100",
            lot="1",
            lot_area_sqft=5000.0,
            source_name="Official parcel fixture",
        ),
        zoning_record=ZoningRecord(base_zone="R-1", source_names=["Official zoning fixture"]),
        zoning_rules={
            "max_stories": 5,
            "max_lot_coverage_pct": 70.0,
            "source_sections": [
                {
                    "document_id": "official_doc",
                    "chunk_id": "height-coverage",
                    "section_title": "Development standards",
                    "page_number": 12,
                    "supporting_text": "Five stories and seventy percent coverage.",
                    "supports": [
                        {"field": "max_stories"},
                        {"field": "max_lot_coverage_pct"},
                    ],
                }
            ],
        },
        regulatory_documents=[
            RegulatoryDocumentContext(
                document_id="official_doc",
                title="Official Zoning Code",
                document_type="zoning_ordinance",
                source_role="primary",
                official=True,
                registry_source="local deterministic fixture",
                effective_date="2025-01-01",
                status="active",
                legal_status="adopted",
            )
        ],
        calculation_result={
            "envelope": {
                "lot_area_sq_ft": 5000.0,
                "max_lot_coverage_pct": 70.0,
                "applied_max_stories": 5,
                "coverage_limited_footprint_sq_ft": 3500.0,
                "preliminary_gross_envelope_sq_ft": 17500.0,
                "formula": "lot area * coverage / 100 * stories",
            }
        },
    )


def _print_result(label: str, context: ValidationContext) -> None:
    result = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, result)
    print(label)
    print(f"Status: {result.status.value}")
    print(f"Report generation allowed: {result.report_generation_allowed}")
    print(f"Report mode: {payload.report_mode.value}")
    for field_name in (
        "coverage_limited_footprint_sq_ft",
        "preliminary_gross_envelope_sq_ft",
        "raw_estimated_unit_capacity",
        "preliminary_unit_planning_estimate",
    ):
        state = "verified" if field_name in payload.verified_facts else "unverified"
        print(f"{field_name}: {state}")
    for issue in result.issues:
        print(f"Issue: {issue.code.value}")
    if "max_stories" in payload.fallback_messages:
        print("Safe report message:")
        print(payload.fallback_messages["max_stories"])


def main() -> None:
    """Run deterministic Phase 11 examples without network or LLM access."""
    valid = _valid_context()
    _print_result("Scenario A: Valid analysis", valid)

    unsupported = valid.model_copy(deep=True)
    unsupported.zoning_rules = deepcopy(unsupported.zoning_rules)
    unsupported.zoning_rules["source_sections"] = []
    _print_result("\nScenario B: Unsupported max stories", unsupported)

    conflicting = valid.model_copy(deep=True)
    conflicting.regulatory_assertions = [
        RegulatoryAssertion(
            field_name="max_stories",
            value=5,
            source_document_id="official_doc_a",
            source_section_id="stories-a",
            document_status="active",
            regulatory_scope="R-1",
            standard_kind="maximum",
        ),
        RegulatoryAssertion(
            field_name="max_stories",
            value=6,
            source_document_id="official_doc_b",
            source_section_id="stories-b",
            document_status="active",
            regulatory_scope="R-1",
            standard_kind="maximum",
        ),
    ]
    _print_result("\nScenario C: Conflicting sources", conflicting)

    contaminated = valid.model_copy(deep=True)
    contaminated.zoning_rules["source_sections"] = [
        {"document_id": "official_doc", "chunk_id": "coverage-only", "page_number": 12, "supporting_text": "Seventy percent coverage.", "supports": [{"field": "max_lot_coverage_pct"}]}
    ]
    contaminated.unit_estimate = {
        "estimate": {
            "preliminary_gross_envelope_sq_ft": 17500.0,
            "planning_efficiency_pct": 80.0,
            "average_unit_size_sq_ft": 700.0,
            "raw_estimated_unit_capacity": 20.0,
            "preliminary_unit_planning_estimate": 20,
            "formula": "gross envelope * efficiency / 100 / average unit size",
        }
    }
    _print_result("\nScenario D: Unverified input contaminates derived values", contaminated)

    unrelated = valid.model_copy(deep=True)
    unrelated.zoning_rules["source_sections"] = [
        {
            "document_id": "official_doc",
            "chunk_id": "uses-only",
            "page_number": 8,
            "supporting_text": "Permitted principal uses.",
            "supports": [{"field": "permitted_uses"}],
        }
    ]
    _print_result("\nScenario E: Unrelated evidence", unrelated)


if __name__ == "__main__":
    main()
