from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any

import requests

from src.definition_dependency import with_definition_impacts
from src.schemas.uncodified_ordinances import (
    OrdinanceCodeImpact,
    OrdinanceImpactStatus,
    ReconciliationStatus,
    UnresolvedOrdinanceReason,
    UncodifiedOrdinanceInventory,
    UncodifiedOrdinanceRecord,
)


MUNICODE_CODES_CONTENT_URL = "https://api.municode.com/CodesContent"
JERSEY_CITY_PRODUCT_ID = 16093

R1_SECTION_IDS = {"345-41", "CH345ZO_ARTVZODEST_S345-41NEHODI"}
R3_SECTION_IDS = {"345-43", "CH345ZO_ARTVZODEST_S345-43MUITMSEDI"}
GENERAL_R1_R3_DEPENDENCIES = {"345-6", "CH345ZO_ARTIGEPR_S345-6DE"}


def fetch_municode_codes_content(
    *, product_id: int = JERSEY_CITY_PRODUCT_ID, timeout: int = 30
) -> dict[str, Any]:
    response = requests.get(
        MUNICODE_CODES_CONTENT_URL,
        params={"productId": product_id},
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()


def stable_json_hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_municode_uncodified_inventory(
    payload: dict[str, Any],
    *,
    retrieved_at: str | None = None,
    codified_snapshot_id: str,
    codified_through: str | None,
    product_id: int = JERSEY_CITY_PRODUCT_ID,
) -> UncodifiedOrdinanceInventory:
    retrieved = retrieved_at or datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    raw_ordinances = list(payload.get("NewOrds") or [])
    inventory_hash = stable_json_hash(raw_ordinances)
    source_snapshot_id = f"municode-{product_id}-{codified_snapshot_id}-{inventory_hash[:16]}"
    records = [
        _parse_municode_ordinance(item, retrieved_at=retrieved)
        for item in raw_ordinances
    ]
    return UncodifiedOrdinanceInventory(
        source=MUNICODE_CODES_CONTENT_URL,
        source_authority="Municode official Code of Ordinances API",
        product_id=product_id,
        source_snapshot_id=source_snapshot_id,
        inventory_retrieved_at=retrieved,
        inventory_content_hash=inventory_hash,
        codified_snapshot_id=codified_snapshot_id,
        codified_through=codified_through,
        ordinances=records,
    )


def _parse_municode_ordinance(item: dict[str, Any], *, retrieved_at: str) -> UncodifiedOrdinanceRecord:
    ordinance_number = str(item.get("DocumentTitle") or item.get("Title") or item.get("Id"))
    source_locator = f"Municode NewOrds Id {item.get('Id')}; JobId {item.get('JobId')}"
    sections = _section_refs(item)
    chapters = sorted(set(re.findall(r"\b(?:Chapter|CH)\s*(\d{2,3})\b", _impact_text(item), re.I)))
    impact = classify_ordinance_impact(item)
    content_hash = stable_json_hash({
        key: item.get(key)
        for key in (
            "Id", "Title", "DocumentTitle", "Description", "AdoptionDate",
            "EffectiveDate", "AmendedSections", "PdfText", "PDFBlobExists",
        )
    })
    unresolved = impact.impact_status in {
        OrdinanceImpactStatus.AMBIGUOUS_IMPACT,
        OrdinanceImpactStatus.TEXT_UNAVAILABLE,
        OrdinanceImpactStatus.CHAPTER_345_GENERAL_IMPACT,
        OrdinanceImpactStatus.SPECIFIC_SECTION_IMPACT,
        OrdinanceImpactStatus.MAP_ONLY_IMPACT,
        OrdinanceImpactStatus.REDEVELOPMENT_PLAN_ONLY,
    }
    return UncodifiedOrdinanceRecord(
        ordinance_id=str(item.get("Id")),
        ordinance_number=ordinance_number,
        official_title=item.get("Title") or item.get("Description"),
        adopted_date=_date_only(item.get("AdoptionDate")),
        effective_date=_date_only(item.get("EffectiveDate")),
        source_url=item.get("WebViewerUrl"),
        source_locator=source_locator,
        source_authority="Municode official Code of Ordinances API",
        retrieved_at=retrieved_at,
        content_hash=content_hash,
        affected_chapters=chapters,
        affected_sections=sections,
        text_retrieval_available=bool(item.get("PdfText") or item.get("PDFBlobExists")),
        reconciliation_status=(
            ReconciliationStatus.UNRESOLVED
            if unresolved
            else ReconciliationStatus.NOT_RELEVANT
        ),
        impact=impact,
        raw_metadata={
            "job_id": item.get("JobId"),
            "product_id": item.get("ProductId"),
            "is_marked_as_now": item.get("IsMarkedAsNOW"),
            "pdf_blob_exists": item.get("PDFBlobExists"),
        },
    )


def classify_ordinance_impact(item: dict[str, Any]) -> OrdinanceCodeImpact:
    text = _impact_text(item)
    section_ids = _chunk_ids(item)
    section_refs = set(_section_refs(item))
    evidence = _evidence_lines(item)
    has_chapter_345 = bool(re.search(r"\b(?:Chapter|CH)\s*345\b|§\s*345-", text, re.I))
    has_redevelopment = "redevelopment plan" in text.lower()
    has_map = "zoning map" in text.lower()
    affected_345_refs = sorted(ref for ref in section_refs if ref.startswith("345-"))

    if not text.strip():
        return OrdinanceCodeImpact(
            impact_status=OrdinanceImpactStatus.TEXT_UNAVAILABLE,
            unresolved_reasons=[UnresolvedOrdinanceReason.TEXT_UNAVAILABLE],
            diagnostic="official ordinance metadata did not include title, description, sections, or text",
        )
    if has_redevelopment and not has_chapter_345:
        return with_definition_impacts(OrdinanceCodeImpact(
            impact_status=OrdinanceImpactStatus.REDEVELOPMENT_PLAN_ONLY,
            affected_question_categories=["redevelopment_plan"],
            evidence=evidence,
        ), text, source_locator=_source_locator(item))
    if has_map and has_chapter_345 and not affected_345_refs:
        return with_definition_impacts(OrdinanceCodeImpact(
            impact_status=OrdinanceImpactStatus.MAP_ONLY_IMPACT,
            affected_chapters=["345"],
            affected_question_categories=["zoning_map"],
            unresolved_reasons=[UnresolvedOrdinanceReason.MAP_ONLY_IMPACT_UNRESOLVED],
            evidence=evidence,
        ), text, source_locator=_source_locator(item))
    if affected_345_refs:
        affects_r1 = bool((section_refs | set(section_ids)) & (R1_SECTION_IDS | GENERAL_R1_R3_DEPENDENCIES))
        affects_r3 = bool((section_refs | set(section_ids)) & (R3_SECTION_IDS | GENERAL_R1_R3_DEPENDENCIES))
        reasons = []
        if "345-6" in section_refs or "CH345ZO_ARTIGEPR_S345-6DE" in section_ids:
            reasons.append(UnresolvedOrdinanceReason.DEFINITION_DEPENDENCY_UNRESOLVED)
        return with_definition_impacts(OrdinanceCodeImpact(
            impact_status=OrdinanceImpactStatus.SPECIFIC_SECTION_IMPACT,
            affected_chapters=["345"],
            affected_sections=affected_345_refs,
            affected_section_ids=section_ids,
            affects_r1=affects_r1,
            affects_r3=affects_r3,
            affected_question_categories=_question_categories(text),
            unresolved_reasons=reasons,
            evidence=evidence,
        ), text, source_locator=_source_locator(item))
    if has_chapter_345:
        return with_definition_impacts(OrdinanceCodeImpact(
            impact_status=OrdinanceImpactStatus.CHAPTER_345_GENERAL_IMPACT,
            affected_chapters=["345"],
            affects_r1=True,
            affects_r3=True,
            affected_question_categories=_question_categories(text),
            unresolved_reasons=[UnresolvedOrdinanceReason.AMBIGUOUS_SECTION_REFERENCE],
            evidence=evidence,
            diagnostic="Chapter 345 is referenced without specific section-level impact sufficient for promotion",
        ), text, source_locator=_source_locator(item))
    if "zoning" in text.lower():
        return OrdinanceCodeImpact(
            impact_status=OrdinanceImpactStatus.AMBIGUOUS_IMPACT,
            affected_question_categories=_question_categories(text),
            unresolved_reasons=[UnresolvedOrdinanceReason.AMBIGUOUS_CHAPTER_REFERENCE],
            evidence=evidence,
            diagnostic="zoning term appears without deterministic Chapter 345 section binding",
        )
    return OrdinanceCodeImpact(
        impact_status=OrdinanceImpactStatus.NO_CHAPTER_345_IMPACT,
        affected_chapters=sorted(set(re.findall(r"\b(?:Chapter|CH)\s*(\d{2,3})\b", text, re.I))),
        evidence=evidence[:3],
    )


def _source_locator(item: dict[str, Any]) -> str:
    return f"Municode NewOrds Id {item.get('Id')}; amended section metadata"


def _impact_text(item: dict[str, Any]) -> str:
    section_text = " ".join(
        " ".join(str(section.get(key) or "") for key in ("SectionTitle", "ChunkId", "OrdinanceTitle"))
        for section in (item.get("AmendedSections") or [])
    )
    return " ".join(str(item.get(key) or "") for key in ("Title", "DocumentTitle", "Description", "PdfText")) + " " + section_text


def _section_refs(item: dict[str, Any]) -> list[str]:
    refs = set(re.findall(r"(?:§\s*)?(345-\d+(?:\.\d+)?)", _impact_text(item), re.I))
    return sorted(refs)


def _chunk_ids(item: dict[str, Any]) -> list[str]:
    return sorted(
        str(section.get("ChunkId"))
        for section in (item.get("AmendedSections") or [])
        if section.get("ChunkId")
    )


def _evidence_lines(item: dict[str, Any]) -> list[str]:
    values = [item.get("Description")]
    values.extend(section.get("SectionTitle") for section in (item.get("AmendedSections") or []))
    return [str(value).strip() for value in values if str(value or "").strip()]


def _question_categories(text: str) -> list[str]:
    lower = text.lower()
    categories: set[str] = set()
    if "definition" in lower:
        categories.add("definitions")
    if "use" in lower:
        categories.add("permitted_uses")
    if "map" in lower:
        categories.add("zoning_map")
    if "design standard" in lower:
        categories.add("design_standards")
    if "parking" in lower:
        categories.add("parking")
    return sorted(categories)


def _date_only(value: Any) -> str | None:
    if not value:
        return None
    return str(value)[:10]
