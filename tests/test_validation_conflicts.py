from __future__ import annotations

import pytest

from src.validation import (
    NormalizationError,
    RegulatoryAssertion,
    ValidationCode,
    detect_source_conflicts,
    normalize_regulatory_value,
    validate_zoning_analysis,
)
from tests.phase11_helpers import valid_context


def assertion(
    value: object,
    document_id: str,
    *,
    field_name: str = "max_stories",
    status: str = "active",
    supersedes: list[str] | None = None,
    scope: str = "R-1",
) -> RegulatoryAssertion:
    return RegulatoryAssertion(
        field_name=field_name,
        value=value,
        source_document_id=document_id,
        source_section_id=f"{document_id}-section",
        document_status=status,
        regulatory_scope=scope,
        standard_kind="maximum",
        supersedes=supersedes or [],
    )


def test_equivalent_percentage_and_height_values_do_not_conflict() -> None:
    values = [70, "70%", 0.70]
    assert {
        normalize_regulatory_value("max_lot_coverage_pct", value) for value in values
    } == {70.0}
    assert {
        normalize_regulatory_value("max_height_ft", value)
        for value in (55, "55 ft", "55 feet")
    } == {55.0}
    assertions = [
        assertion(value, f"doc-{index}", field_name="max_lot_coverage_pct")
        for index, value in enumerate(values)
    ]
    conflicts, failures = detect_source_conflicts(assertions)
    assert conflicts == {}
    assert failures == []


def test_fractional_story_is_not_silently_truncated() -> None:
    with pytest.raises(NormalizationError):
        normalize_regulatory_value("max_stories", 5.5)


def test_unresolved_story_conflict_blocks_report() -> None:
    context = valid_context()
    context.regulatory_assertions = [assertion(5, "doc-a"), assertion(6, "doc-b")]
    result = validate_zoning_analysis(context)
    assert any(issue.code is ValidationCode.MAX_STORIES_CONFLICT for issue in result.issues)
    assert result.report_generation_allowed is False
    assert "max_stories" in result.conflict_fields


def test_explicit_supersession_resolves_old_document_without_latest_date_rule() -> None:
    assertions = [
        assertion(4, "old-doc", status="superseded"),
        assertion(5, "new-doc", supersedes=["old-doc"]),
    ]
    conflicts, failures = detect_source_conflicts(assertions)
    assert conflicts == {}
    assert failures == []


def test_different_regulatory_scopes_do_not_conflict() -> None:
    assertions = [
        assertion(5, "res-doc", scope="residential"),
        assertion(6, "commercial-doc", scope="commercial"),
    ]
    conflicts, _ = detect_source_conflicts(assertions)
    assert conflicts == {}
