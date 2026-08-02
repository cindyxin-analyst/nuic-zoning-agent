import re

import pytest
from pydantic import ValidationError

from src.schemas.property import ZoningRecord
from src.services.development_analysis_service import build_development_analysis
from tests.phase16_helpers import assertion, base_resolution, property_record, rdp_resolution, rdp_zoning, validation


def _strings(value):
    if isinstance(value, dict):
        for nested in value.values():
            yield from _strings(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from _strings(nested)
    elif isinstance(value, str):
        yield value


@pytest.mark.parametrize(
    "forbidden",
    [
        "raw_score", "internal_score", "applied_caps", "points_awarded",
        "candidate_assertions", "raw_assertions", "internal_trace",
        "validation_trace", "prompt", "chain_of_thought", "selection_candidates",
    ],
)
def test_internal_fields_are_rejected_at_arbitrary_depth(forbidden):
    result = build_development_analysis(
        address="1 Test Street",
        property_record=property_record(),
        zoning_record=ZoningRecord(base_zone="R-1"),
        applicable_documents=base_resolution(),
        validation_result=validation(),
    ).model_dump(mode="json")
    result["calculations"]["maximum_footprint"]["inputs"] = {
        "safe": {"nested": {forbidden: "secret"}}
    }
    from src.schemas.development_analysis import DevelopmentAnalysis
    with pytest.raises(ValidationError, match="Internal field"):
        DevelopmentAnalysis.model_validate(result)


def test_explicit_prohibition_requires_and_keeps_supporting_source():
    result = build_development_analysis(
        address="1 Test Street",
        property_record=property_record(),
        zoning_record=ZoningRecord(base_zone="R-1"),
        applicable_documents=base_resolution(),
        validation_result=validation(assertion("prohibited_uses", ["Heavy industry"])),
    )
    finding = result.potential_development[0]
    assert finding.status == "prohibited"
    assert finding.source_ids
    assert finding.source_document == "Jersey City Land Development Ordinance"


def test_no_permission_found_is_never_prohibited():
    result = build_development_analysis(
        address="1 Test Street",
        property_record=property_record(),
        zoning_record=ZoningRecord(base_zone="R-1"),
        applicable_documents=base_resolution(),
        validation_result=validation(),
    )
    assert {item.status for item in result.potential_development} == {"unknown"}


def test_unresolved_overlay_historic_and_currency_fail_closed():
    result = build_development_analysis(
        address="1 Test Street",
        property_record=property_record(),
        zoning_record=rdp_zoning(),
        applicable_documents=rdp_resolution(
            unresolved=["overlay:layer_query_failed", "historic:layer_query_failed", "document_currency"]
        ),
        validation_result=validation(),
    )
    visible = " ".join(_strings(result.model_dump(mode="json")))
    assert "Unresolved because the official layer query failed" in visible
    assert "Human verification required" in visible
    assert "Not detected" not in visible
    # Layer and unrelated currency failures remain visible, but do not globally
    # block verified redevelopment-plan topics.
    assert result.analysis_status == "partial"


def test_all_user_visible_language_is_cautious():
    result = build_development_analysis(
        address="1 Test Street",
        property_record=property_record(),
        zoning_record=ZoningRecord(base_zone="R-1"),
        applicable_documents=base_resolution(),
        validation_result=validation(assertion("permitted_uses", ["Residential"])),
    )
    text = "\n".join(_strings(result.model_dump(mode="json")))
    banned = (
        r"\bApproved\b", r"\bGuaranteed\b", r"Definitely permitted",
        r"Fully compliant", r"You can build", r"Development is allowed",
        r"Guaranteed buildable",
    )
    assert not any(re.search(pattern, text, re.IGNORECASE) for pattern in banned)
