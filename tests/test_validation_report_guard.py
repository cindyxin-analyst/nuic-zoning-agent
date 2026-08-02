from __future__ import annotations

import pytest

from src.validation import (
    ReportGenerationBlockedError,
    build_validated_report_payload,
    ensure_report_generation_allowed,
    validate_zoning_analysis,
)
from src.validation.report_guard import COVERAGE_FALLBACK, MAX_STORIES_FALLBACK
from tests.phase11_helpers import valid_context


def test_validated_payload_contains_only_verified_rule_facts() -> None:
    context = valid_context()
    validation = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, validation)
    assert payload.report_generation_allowed is True
    assert payload.verified_facts["max_stories"] == 5
    assert payload.verified_facts["max_lot_coverage_pct"] == 70.0
    assert payload.fallback_messages == {}


def test_unsupported_story_and_coverage_values_cannot_enter_report() -> None:
    context = valid_context()
    context.zoning_rules = {
        "max_stories": 5,
        "max_lot_coverage_pct": 70,
        "source_sections": [],
    }
    validation = validate_zoning_analysis(context)
    payload = build_validated_report_payload(context, validation)
    assert payload.report_generation_allowed is False
    assert payload.verified_facts.get("max_stories") is None
    assert payload.verified_facts.get("max_lot_coverage_pct") is None
    assert payload.fallback_messages["max_stories"] == MAX_STORIES_FALLBACK
    assert payload.fallback_messages["max_lot_coverage_pct"] == COVERAGE_FALLBACK
    with pytest.raises(ReportGenerationBlockedError, match="MAX_STORIES_EVIDENCE_MISSING"):
        ensure_report_generation_allowed(validation)


def test_guard_allows_validated_factual_report() -> None:
    validation = validate_zoning_analysis(valid_context())
    ensure_report_generation_allowed(validation)
