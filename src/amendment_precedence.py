from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class AmendmentRelationshipError(Exception):
    """Raised when amendment applicability cannot be established safely."""


@dataclass(frozen=True)
class EffectiveEvidenceResult:
    evidence: list[dict[str, Any]]
    diagnostics: list[str]


def select_effective_evidence(
    evidence: list[dict[str, Any]],
    documents: dict[str, dict[str, Any]],
    *,
    subdistrict: str | None,
    question_category: str,
) -> EffectiveEvidenceResult:
    """Apply only explicit, verified amendment relationships and supersession."""
    output: list[dict[str, Any]] = []
    diagnostics: list[str] = []
    applicable_amendments: list[dict[str, Any]] = []
    for item in evidence:
        document = documents.get(str(item.get("document_id")), {})
        if document.get("document_type") != "redevelopment_plan_amendment":
            output.append(dict(item))
            continue
        parent = document.get("amends_document_id") or document.get("parent_document_id")
        relationship_status = document.get("amendment_relationship_status")
        if not parent or relationship_status != "verified":
            diagnostics.append(f"unresolved_amendment_relationship:{item.get('document_id')}")
            continue
        zones = document.get("affected_zones")
        if zones and subdistrict not in zones:
            continue
        categories = document.get("affected_rule_categories")
        if categories and question_category not in categories:
            continue
        amended = dict(item)
        amended["amends_document_id"] = parent
        amended["assertion_value_origin"] = "amendment"
        applicable_amendments.append(amended)

    superseded: dict[str, str] = {}
    for amendment in applicable_amendments:
        document = documents[str(amendment["document_id"])]
        for section_id in document.get("supersedes_section_ids", []):
            superseded[section_id] = str(amendment["document_id"])
    for item in output:
        section_id = item.get("section_id") or item.get("source_section_id")
        if section_id in superseded:
            item["superseded_by_document_id"] = superseded[section_id]
            item["effective_for_current_rule"] = False
        else:
            item["effective_for_current_rule"] = True
    for item in applicable_amendments:
        item["effective_for_current_rule"] = True
    effective = [item for item in output if item.get("effective_for_current_rule", True)]
    effective.extend(applicable_amendments)
    effective.sort(key=lambda item: (
        0 if item.get("assertion_value_origin") == "amendment" else 1,
        item.get("document_priority", 999), str(item.get("chunk_id", "")),
    ))
    return EffectiveEvidenceResult(effective, diagnostics)
