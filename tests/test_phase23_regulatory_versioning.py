from datetime import date

import pytest
from pydantic import ValidationError

from src.document_resolver import load_registry
from src.regulatory_precedence import resolve_regulatory_precedence
from src.schemas.documents import RegulatoryDocument
from src.schemas.regulatory_assertion import RegulatoryAssertion
from src.schemas.regulatory_precedence import ProceduralRequirement, RegulatoryRule


def rule(rule_id: str, value: object, document: str, kind: str, **updates):
    return RegulatoryRule(
        rule_id=rule_id, rule_type="max_height_ft", value=value,
        source_document_id=document, authority_level="municipal", document_type=kind,
        source_page=4, source_section="§ 4", source_text_excerpt=f"Height: {value}",
        **updates,
    )


def test_newer_amendment_supersedes_older_plan():
    result = resolve_regulatory_precedence([
        rule("old", 80, "plan", "redevelopment_plan"),
        rule("new", 100, "amendment", "redevelopment_plan_amendment",
             effective_date=date(2025, 1, 1), supersedes_document_ids=["plan"]),
    ], {}, date(2026, 1, 1))
    assert result.status == "resolved"
    assert result.selected_rules["max_height_ft"].value == 100
    assert "old" in result.excluded_rule_ids


def test_expired_document_not_used():
    result = resolve_regulatory_precedence([
        rule("expired", 80, "old", "redevelopment_plan", valid_to=date(2020, 1, 1)),
        rule("current", 60, "base", "municipal_zoning_ordinance"),
    ], {}, date(2026, 1, 1))
    assert result.selected_rules["max_height_ft"].value == 60
    assert "expired" in result.excluded_rule_ids


def test_conflicting_rules_fail_closed():
    result = resolve_regulatory_precedence([
        rule("a", 60, "ordinance-a", "municipal_zoning_ordinance"),
        rule("b", 80, "ordinance-b", "municipal_zoning_ordinance"),
    ], {}, date(2026, 1, 1))
    assert result.status == "requires_review"
    assert result.review_message == "Requires Review"
    assert result.selected_rules == {}
    assert result.conflicts[0].candidate_sources == ["ordinance-a", "ordinance-b"]


def test_rule_keeps_source_lineage():
    item = rule("a", 60, "ordinance-a", "municipal_zoning_ordinance")
    assert item.source_page == 4
    assert item.source_section == "§ 4"
    assertion = RegulatoryAssertion(
        field_name="height", value=60, source_document_id="ordinance-a",
        source_page=4, source_section="§ 4", source_text_excerpt="60 feet",
        authority_level="municipal", effective_date="2025-01-01",
        valid_as_of="2026-01-01", spatial_scope="R-3",
    )
    assert assertion.source_text_excerpt == "60 feet"


def test_procedural_rules_separate_from_dimensional_rules():
    procedure = ProceduralRequirement(
        requirement_id="notice", requirement_type="notice_requirements",
        description="Notice before hearing", public_hearing=True,
        notice_requirements=["200-foot notice"], source_document_id="mlul",
    )
    assert procedure.public_hearing is True
    with pytest.raises(ValidationError):
        ProceduralRequirement(
            requirement_id="bad", requirement_type="height",
            description="Improper dimensional rule", max_height_ft=80,
            source_document_id="mlul",
        )


def test_existing_document_registry_backward_compatible():
    registry = load_registry()
    legacy = registry["documents"]["jersey_city_ldo"]
    document = RegulatoryDocument(
        document_id="jersey_city_ldo",
        title=legacy["document_title"],
        document_type=legacy["document_type"],
    )
    assert document.retrieval_method == "legacy_registry"
    assert document.is_current is True
