from __future__ import annotations

from typing import Any

from src.external_sources.link_builder import build_external_source_link
from src.external_sources.models import ExternalSourcePropertyContext
from src.external_sources.registry import get_external_source_registry
from src.schemas.property import PropertyRecord
from src.schemas.property_research import (
    PropertyResearchLink,
    PropertyResearchLinksPayload,
)


def property_context_from_record(
    property_record: PropertyRecord | None,
    *,
    address: str | None = None,
) -> ExternalSourcePropertyContext:
    if property_record is None:
        return ExternalSourcePropertyContext(address=address)
    return ExternalSourcePropertyContext(
        address=address,
        normalized_address=property_record.normalized_address,
        block=property_record.block,
        lot=property_record.lot,
        latitude=property_record.latitude,
        longitude=property_record.longitude,
        municipality="Jersey City",
        state="NJ",
    )


def property_context_from_analysis_dict(
    result: dict[str, Any] | None,
) -> ExternalSourcePropertyContext:
    if not result:
        return ExternalSourcePropertyContext()
    location = result.get("location") or {}
    parcel = result.get("parcel") or {}
    return ExternalSourcePropertyContext(
        address=location.get("input_address"),
        normalized_address=location.get("matched_address") or location.get("normalized_address"),
        block=parcel.get("block"),
        lot=parcel.get("lot"),
        latitude=location.get("latitude"),
        longitude=location.get("longitude"),
        municipality="Jersey City",
        state="NJ",
        zip_code=location.get("zip_code"),
    )


def get_property_research_links(
    property_record: PropertyRecord | None = None,
    *,
    address: str | None = None,
    context: ExternalSourcePropertyContext | None = None,
) -> PropertyResearchLinksPayload:
    resolved_context = context or property_context_from_record(
        property_record, address=address
    )
    output: list[PropertyResearchLink] = []
    seen: set[str] = set()
    for source in get_external_source_registry():
        if source.lifecycle_status() in {"disabled", "deprecated"} or source.source_id in seen:
            continue
        try:
            url = build_external_source_link(source, resolved_context)
        except Exception:
            continue
        seen.add(source.source_id)
        output.append(PropertyResearchLink(
            source_id=source.source_id,
            name=source.name,
            description=source.description,
            purpose=source.purpose,
            category=source.category.value,
            url=url,
            requires_login=source.requires_login,
            access_label="Login required" if source.requires_login else (
                "Public / separate account may be required"
                if source.access_type.value == "mixed" else "Public access"
            ),
            official_or_primary_source=source.official_or_primary_source,
            display_order=source.display_order,
            source_type=source.source_type.value,
            authority_level=source.authority_level.value,
            account_may_be_required=source.account_may_be_required,
        ))
    return PropertyResearchLinksPayload(
        links=sorted(output, key=lambda item: (item.display_order, item.source_id))
    )
