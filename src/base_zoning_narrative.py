from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Iterable

from src.municode_ldo_provider import MunicodeLdoProvider
from src.property_question_topics import classify_question_topics
from src.regulatory_routing import base_zoning_result_from_context
from src.schemas.development_analysis import PropertySummary
from src.schemas.municode import MunicodeSection
from src.schemas.property import PropertyRecord, ZoningRecord
from src.schemas.regulatory_routing import (
    BaseZoningNarrativeResponse,
    MunicodeSupportingSourceView,
    SpatialRestrictionResult,
    SpatialFeatureMatch,
    SpatialQueryStatus,
)


def _restriction(
    zoning: ZoningRecord, key: str, values: list[str]
) -> SpatialRestrictionResult:
    embedded = getattr(zoning, f"{key}_result", None)
    if embedded is not None:
        return embedded
    raw = zoning.spatial_query_status.get(key, "unresolved")
    if values:
        status = SpatialQueryStatus.INTERSECTED
    elif raw in {"not_detected", "resolved"}:
        status = SpatialQueryStatus.NOT_DETECTED
    elif raw == "query_failed":
        status = SpatialQueryStatus.QUERY_FAILED
    else:
        status = SpatialQueryStatus.NOT_QUERIED
    return SpatialRestrictionResult(
        restriction_type=key,
        status=status,
        query_succeeded=status in {
            SpatialQueryStatus.INTERSECTED,
            SpatialQueryStatus.NOT_DETECTED,
        },
        feature_count=len(values),
        intersecting_features=[
            SpatialFeatureMatch(feature_id=f"{key}:{index}", name=value)
            for index, value in enumerate(values)
        ],
        source_layer=f"Jersey City {key.title()} Layer",
        queried_at=datetime.now(timezone.utc),
        error_type=(
            "LayerQueryFailed"
            if status is SpatialQueryStatus.QUERY_FAILED
            else None
        ),
        error_message=(
            f"The official {key} layer query failed."
            if status is SpatialQueryStatus.QUERY_FAILED
            else f"The official {key} layer was not evaluated."
            if status is SpatialQueryStatus.NOT_QUERIED
            else None
        ),
    )


def _bounded_summary(text: str, limit: int = 420) -> str:
    clean = " ".join(text.split())
    sentences = re.split(r"(?<=[.;])\s+", clean)
    selected: list[str] = []
    size = 0
    for sentence in sentences:
        if not sentence:
            continue
        if selected and size + len(sentence) > limit:
            break
        selected.append(sentence)
        size += len(sentence)
    return " ".join(selected) or clean[:limit]


def _source_views(
    controlling: Iterable[MunicodeSection],
    referenced: Iterable[MunicodeSection],
    topics: list[str],
) -> list[MunicodeSupportingSourceView]:
    output: list[MunicodeSupportingSourceView] = []
    for role, sections in (
        ("Controlling base-zoning district rule", controlling),
        ("Directly referenced Chapter 345 rule", referenced),
    ):
        for section in sections:
            output.append(
                MunicodeSupportingSourceView(
                    source_number=len(output) + 1,
                    document="Jersey City Code of Ordinances",
                    locator=section.official_locator,
                    source_role=role,
                    chapter=section.chapter,
                    article=section.article,
                    section_identifier=section.section_identifier,
                    heading=section.heading,
                    subsection_path=section.subsection_path,
                    full_applicable_text=section.full_text,
                    relevant_excerpt=_bounded_summary(section.full_text),
                    topics_supported=topics,
                )
            )
    return output


def compose_base_zoning_analysis(
    *,
    address: str,
    question: str,
    property_record: PropertyRecord,
    zoning_record: ZoningRecord,
    provider: MunicodeLdoProvider | None = None,
) -> BaseZoningNarrativeResponse:
    base = base_zoning_result_from_context(zoning_record)
    if not base.zone_code:
        raise ValueError("A resolved base-zoning district is required for the LDO route.")
    bundle = (provider or MunicodeLdoProvider()).get_district_bundle(base.zone_code)
    topics = [topic.value for topic in classify_question_topics(question)]
    controlling_text = "\n\n".join(
        section.full_text for section in bundle.controlling_sections
    )
    reference_text = "\n\n".join(
        _bounded_summary(section.full_text, 260)
        for section in bundle.cross_referenced_sections
    )
    analysis = (
        f"The parcel is in the {bundle.district} — {bundle.district_name} district. "
        "Its controlling district section states the following applicable rules: "
        f"{_bounded_summary(controlling_text, 1400)}"
    )
    if reference_text:
        analysis += (
            "\n\nThe district section also expressly refers to other Chapter 345 "
            f"provisions that may affect the proposal: {reference_text}"
        )
    analysis += (
        "\n\nParking, accessory structures, design review, permits, variances, and "
        "nonconforming rights apply only as stated in the controlling section and "
        "its cited Chapter 345 provisions. Project-specific relief cannot be decided "
        "without a proposed use and dimensional plan."
    )
    historic = _restriction(
        zoning_record,
        "historic",
        [zoning_record.historic_district] if zoning_record.historic_district else [],
    )
    overlay = _restriction(zoning_record, "overlay", zoning_record.overlay_zones)
    return BaseZoningNarrativeResponse(
        address=address,
        normalized_address=property_record.normalized_address,
        parcel_summary=PropertySummary(
            input_address=address,
            normalized_address=property_record.normalized_address,
            block=property_record.block,
            lot=property_record.lot,
            lot_area_sqft=property_record.lot_area_sqft,
            lot_width_ft=property_record.lot_width_ft,
            lot_depth_ft=property_record.lot_depth_ft,
            parcel_verified=property_record.parcel_geometry is not None,
        ),
        base_zoning=base.model_copy(
            update={"zone_name": base.zone_name or bundle.district_name}
        ),
        historic_result=historic,
        overlay_result=overlay,
        controlling_source=(
            "Jersey City Code of Ordinances, Chapter 345, "
            + "; ".join(
                section.official_locator for section in bundle.controlling_sections
            )
        ),
        analysis=analysis,
        supporting_sources=_source_views(
            bundle.controlling_sections,
            bundle.cross_referenced_sections,
            topics,
        ),
        warnings=[
            warning
            for warning in (
                base.warning,
                historic.warning,
                overlay.warning,
            )
            if warning
        ],
        audit_metadata={
            "code_version": bundle.code_version,
            "retrieved_at": bundle.retrieved_at.isoformat(),
            "checksum": bundle.checksum,
            "node_ids": [
                section.node_id
                for section in [
                    *bundle.controlling_sections,
                    *bundle.cross_referenced_sections,
                ]
            ],
            "refresh_policy": bundle.refresh_policy,
        },
    )
