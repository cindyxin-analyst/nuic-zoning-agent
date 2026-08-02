from __future__ import annotations

from src.validation import (
    RegulatoryDocumentContext,
    ValidationCode,
    validate_zoning_analysis,
)
from src.validation.evidence import canonicalize_evidence_target_field
from tests.phase11_helpers import valid_context


def _replace_evidence(*, target: str | None, document_id: str = "official_doc", locator: bool = True):
    reference = {
        "document_id": document_id,
        "supports": ([{"field": target}] if target is not None else []),
    }
    if locator:
        reference["chunk_id"] = "evidence-chunk"
    return reference


def _codes(context) -> set[ValidationCode]:
    return {issue.code for issue in validate_zoning_analysis(context).issues}


def test_canonical_evidence_aliases_are_field_specific() -> None:
    assert canonicalize_evidence_target_field("maximum_stories") == "max_stories"
    assert canonicalize_evidence_target_field("building_coverage") == "max_lot_coverage_pct"


def test_unrelated_evidence_does_not_verify_max_stories() -> None:
    context = valid_context()
    context.zoning_rules["source_sections"] = [  # type: ignore[index]
        _replace_evidence(target="permitted_uses")
    ]
    codes = _codes(context)
    assert ValidationCode.EVIDENCE_TARGET_MISMATCH in codes
    assert ValidationCode.MAX_STORIES_EVIDENCE_MISSING in codes


def test_coverage_evidence_does_not_verify_stories() -> None:
    context = valid_context()
    context.zoning_rules["source_sections"] = [  # type: ignore[index]
        _replace_evidence(target="max_lot_coverage_pct")
    ]
    assert ValidationCode.MAX_STORIES_EVIDENCE_MISSING in _codes(context)


def test_evidence_without_target_fails_closed() -> None:
    context = valid_context()
    context.zoning_rules["source_sections"] = [  # type: ignore[index]
        _replace_evidence(target=None)
    ]
    assert ValidationCode.EVIDENCE_TARGET_MISSING in _codes(context)


def test_unknown_document_reference_is_invalid() -> None:
    context = valid_context()
    context.zoning_rules["source_sections"] = [  # type: ignore[index]
        _replace_evidence(target="max_stories", document_id="unknown")
    ]
    assert ValidationCode.EVIDENCE_DOCUMENT_UNKNOWN in _codes(context)


def test_unofficial_document_cannot_be_only_evidence() -> None:
    context = valid_context()
    context.regulatory_documents[0].official = False
    assert ValidationCode.EVIDENCE_DOCUMENT_UNOFFICIAL in _codes(context)


def test_superseded_document_cannot_be_only_current_evidence() -> None:
    context = valid_context()
    context.regulatory_documents[0].status = "superseded"
    assert ValidationCode.EVIDENCE_DOCUMENT_SUPERSEDED in _codes(context)


def test_superseded_chunk_cannot_be_only_current_evidence() -> None:
    context = valid_context()
    reference = _replace_evidence(target="max_stories")
    reference["superseded_by_document_id"] = "amendment-doc"
    reference["effective_for_current_rule"] = False
    context.zoning_rules["source_sections"] = [reference]  # type: ignore[index]
    assert ValidationCode.EVIDENCE_DOCUMENT_SUPERSEDED in _codes(context)


def test_missing_locator_is_invalid() -> None:
    context = valid_context()
    context.zoning_rules["source_sections"] = [  # type: ignore[index]
        _replace_evidence(target="max_stories", locator=False)
    ]
    assert ValidationCode.EVIDENCE_LOCATOR_MISSING in _codes(context)


def test_final_value_without_source_assertion_is_not_claimed_conflict_checked() -> None:
    context = valid_context()
    context.zoning_rules = {
        "max_stories": 5,
        "max_lot_coverage_pct": 70,
        "source_sections": [],
    }
    assert ValidationCode.SOURCE_ASSERTIONS_INCOMPLETE in _codes(context)
