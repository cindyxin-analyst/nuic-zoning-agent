from __future__ import annotations

from datetime import date
from hashlib import sha256
import html
import json
from pathlib import Path
import re
from typing import Any, Iterable

from src.document_resolver import load_registry
from src.schemas.development_analysis import DevelopmentSource


CHUNKS_ROOT = Path("storage/chunks")
FULL_SOURCE_UNAVAILABLE = (
    "Source content could not be fully reconstructed from the current indexed artifacts.\n\n"
    "The supported rule values remain visible above, but this source section requires "
    "administrator re-ingestion."
)


def _normalized_hash(text: str) -> str:
    return sha256(" ".join(text.split()).casefold().encode("utf-8")).hexdigest()


def sanitize_source_text(text: str) -> str:
    """Convert any residual untrusted HTML to inert ordinance text."""
    cleaned = re.sub(
        r"<\s*(script|style|iframe)\b[^>]*>.*?<\s*/\s*\1\s*>",
        "", text, flags=re.IGNORECASE | re.DOTALL,
    )
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    return html.unescape(cleaned).strip()


def _remove_overlap(previous: str, current: str) -> str:
    maximum = min(len(previous), len(current), 4000)
    for size in range(maximum, 11, -1):
        if previous[-size:] == current[:size]:
            return current[size:].lstrip("\n")
    return current


def reconstruct_source_section(
    document_id: str,
    section_id: str,
    chunk_ids: Iterable[str] | None = None,
    *,
    chunks_root: Path = CHUNKS_ROOT,
) -> tuple[str | None, str, dict[str, Any]]:
    """Reassemble one indexed website section in original chunk order."""
    path = chunks_root / f"{document_id}.jsonl"
    if not path.is_file():
        return None, "SOURCE_CHUNKS_MISSING", {}
    requested = set(chunk_ids or [])
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [row for row in rows if str(row.get("section_id") or "") == section_id]
    if requested:
        selected = [row for row in rows if str(row.get("chunk_id")) in requested]
        if selected:
            rows = selected
    if not rows:
        return None, "SOURCE_SECTION_RECONSTRUCTION_FAILED", {}
    rows.sort(key=lambda row: str(row.get("chunk_id") or ""))
    parts: list[str] = []
    for row in rows:
        text = sanitize_source_text(str(row.get("text") or ""))
        if parts:
            text = _remove_overlap(parts[-1], text)
        if text:
            parts.append(text)
    if not parts:
        return None, "SOURCE_CONTENT_PARTIAL", {}
    first = rows[0]
    return "\n\n".join(parts), "AVAILABLE", {
        "section_number": first.get("section_number"),
        "section_title": first.get("section"),
        "chunk_ids": [row.get("chunk_id") for row in rows],
    }


def _source_group(source: DevelopmentSource) -> str:
    supported = " ".join(source.supports).casefold()
    section = f"{source.section or ''} {source.section_title or ''}".casefold()
    if source.display_mode == "Parcel Data Summary":
        return "Parcel / GIS Sources"
    if "parking" in supported or "parking" in section:
        return "Parking Regulations"
    if "affordable" in supported or "affordable" in section:
        return "Affordable Housing Regulations"
    if "overlay" in supported:
        return "Overlay Regulations"
    if "historic" in supported:
        return "Historic Regulations"
    if "procedure" in supported or "approval" in supported:
        return "Procedural Requirements"
    if source.authority_role == "Controlling Zoning Ordinance":
        return "Controlling District Regulation"
    return "Applicable General Zoning Provisions"


def collect_full_applicable_web_source_content(
    development_analysis: Any,
    applicable_document_ids: Iterable[str] | None = None,
    verified_rules: Iterable[Any] | None = None,
    supporting_sources: Iterable[DevelopmentSource] | None = None,
) -> list[DevelopmentSource]:
    """Restore only sections already used by the validated non-RDP source graph."""
    del verified_rules
    registry = load_registry().get("documents", {})
    allowed = set(applicable_document_ids or [])
    sources = list(supporting_sources or development_analysis.sources)
    restored: list[DevelopmentSource] = []
    seen: dict[tuple[str, str, str], int] = {}
    for source in sources:
        document_id = source.document_id or ""
        if allowed and document_id and document_id not in allowed:
            continue
        if document_id == "jersey_city_ldo":
            if source.section_id:
                content, status, metadata = reconstruct_source_section(document_id, source.section_id, source.chunk_ids)
            else:
                content, status, metadata = None, "SOURCE_SECTION_RECONSTRUCTION_FAILED", {}
            record = registry.get(document_id, {})
            enriched = source.model_copy(update={
                "publisher": record.get("publisher") or "City of Jersey City",
                "authority_role": "Controlling Zoning Ordinance",
                "chapter": "Chapter 345",
                "section_number": metadata.get("section_number"),
                "section_title": metadata.get("section_title") or source.section,
                "full_applicable_content": content or FULL_SOURCE_UNAVAILABLE,
                "verification_status": status,
                "valid_as_of": (
                    date.fromisoformat(record["last_verified"])
                    if record.get("last_verified") else None
                ),
                "source_type": "website_regulation",
                "display_mode": "Full Applicable Web Section",
                "chunk_ids": metadata.get("chunk_ids") or source.chunk_ids,
            })
        elif source.document_id is None:
            fields = development_analysis.property_summary
            facts = [
                f"Block: {fields.block}" if fields.block else None,
                f"Lot: {fields.lot}" if fields.lot else None,
                f"Parcel area: {fields.lot_area_sqft:g} sq ft" if fields.lot_area_sqft else None,
                f"Property address: {fields.normalized_address}",
            ]
            enriched = source.model_copy(update={
                "authority_role": "Public GIS screening source",
                "full_applicable_content": "\n".join(item for item in facts if item),
                "verification_status": "Public GIS screening source",
                "source_type": "parcel_gis",
                "display_mode": "Parcel Data Summary",
            })
        else:
            enriched = source
        content = enriched.full_applicable_content or enriched.excerpt or ""
        key = (enriched.document_id or enriched.document, enriched.section_id or enriched.section or "", _normalized_hash(content))
        if key in seen:
            index = seen[key]
            existing = restored[index]
            restored[index] = existing.model_copy(update={
                "supports": list(dict.fromkeys([*existing.supports, *enriched.supports]))
            })
            continue
        seen[key] = len(restored)
        restored.append(enriched.model_copy(update={"source_group": _source_group(enriched)}))
    group_order = (
        "Controlling District Regulation", "Applicable General Zoning Provisions",
        "Parking Regulations", "Affordable Housing Regulations", "Overlay Regulations",
        "Historic Regulations", "Procedural Requirements", "Official Planning Guidance",
        "Parcel / GIS Sources",
    )
    order = {name: index for index, name in enumerate(group_order)}
    return sorted(restored, key=lambda source: order.get(source.source_group or "", 99))
