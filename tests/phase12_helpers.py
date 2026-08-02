from __future__ import annotations

from src.validation import (
    RegulatoryAssertion,
    build_validated_report_payload,
    validate_zoning_analysis,
)
from tests.phase11_helpers import valid_context


def confidence_inputs(*, use: bool = True, parking: bool = True):
    context = valid_context()
    assertions = [
        RegulatoryAssertion(field_name="max_stories", raw_value=5, source_document_id="official_doc", source_section_id="height", document_status="active", official=True),
        RegulatoryAssertion(field_name="max_lot_coverage_pct", raw_value=70, source_document_id="official_doc", source_section_id="coverage", document_status="active", official=True),
    ]
    if use:
        assertions.append(RegulatoryAssertion(field_name="permitted_uses", raw_value=["Residential"], source_document_id="official_doc", source_section_id="uses", document_status="active", official=True))
    if parking:
        assertions.append(RegulatoryAssertion(field_name="parking_rules", raw_value="One space per dwelling unit", source_document_id="official_doc", source_section_id="parking", document_status="active", official=True))
    context.regulatory_assertions = [item.model_copy(deep=True) for item in assertions]
    validation = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, validation)
    return context, validation, payload, assertions
