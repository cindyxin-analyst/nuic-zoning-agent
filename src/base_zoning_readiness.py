from __future__ import annotations

import json
from pathlib import Path

from src.base_zoning_pipeline import build_topic_request, load_base_zoning_districts
from src.schemas.base_zoning import (
    BaseZoningReadinessMatrix,
    BaseZoningTopic,
    DistrictReadiness,
    DistrictTopicReadiness,
    DistrictType,
    TopicReadinessStatus,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LDO_PATH = PROJECT_ROOT / "storage" / "extracted" / "jersey_city_ldo.json"

READINESS_TOPICS = [
    BaseZoningTopic.PRINCIPAL_PERMITTED_USES,
    BaseZoningTopic.CONDITIONAL_USES,
    BaseZoningTopic.BUILDING_HEIGHT,
    BaseZoningTopic.MAXIMUM_STORIES,
    BaseZoningTopic.SETBACKS,
    BaseZoningTopic.BUILDING_COVERAGE,
    BaseZoningTopic.PARKING,
    BaseZoningTopic.ACCESSORY_STRUCTURES,
    BaseZoningTopic.NONCONFORMING_USE,
    BaseZoningTopic.NONCONFORMING_STRUCTURE,
    BaseZoningTopic.ZONING_PERMIT,
    BaseZoningTopic.SITE_PLAN_REVIEW,
    BaseZoningTopic.CONDITIONAL_USE_APPROVAL,
    BaseZoningTopic.VARIANCE,
    BaseZoningTopic.HISTORIC_REQUIREMENTS,
    BaseZoningTopic.OVERLAY_REQUIREMENTS,
]


def build_base_zoning_readiness_matrix(
    *,
    districts: list[str] | None = None,
    topics: list[BaseZoningTopic] | None = None,
) -> BaseZoningReadinessMatrix:
    district_defs = load_base_zoning_districts()
    selected_districts = districts or list(district_defs.keys())
    selected_topics = topics or list(READINESS_TOPICS)
    indexed_sections = _indexed_section_ids()
    entries: list[DistrictTopicReadiness] = []
    blockers: list[str] = []
    for district in selected_districts:
        definition = district_defs[district]
        for topic in selected_topics:
            request = build_topic_request(district=district, topic=topic)
            section_ids = request.allowed_section_ids
            indexed = bool(section_ids) and all(section_id in indexed_sections for section_id in section_ids)
            readiness, notes = classify_topic_readiness(
                district=district,
                district_type=definition.district_type,
                topic=topic,
                section_ids=section_ids,
                scope_fallback_used=request.scope_fallback_used,
                indexed=indexed,
            )
            if readiness in {
                TopicReadinessStatus.BLOCKED_MISSING_SECTION,
                TopicReadinessStatus.BLOCKED_MISSING_EVIDENCE,
                TopicReadinessStatus.BLOCKED_CURRENCY,
            }:
                blockers.append(f"{district}:{topic.value}:{readiness.value}")
            entries.append(
                DistrictTopicReadiness(
                    district=district,
                    topic=topic,
                    readiness=readiness,
                    section_ids=section_ids,
                    evidence_ready=indexed and readiness == TopicReadinessStatus.READY,
                    indexed=indexed,
                    notes=notes,
                )
            )
    overall = DistrictReadiness.READY
    if blockers:
        overall = DistrictReadiness.PARTIAL
    if entries and all(entry.readiness.value.startswith("blocked") for entry in entries):
        overall = DistrictReadiness.BLOCKED
    return BaseZoningReadinessMatrix(
        document_id="jersey_city_ldo",
        districts=selected_districts,
        topics=selected_topics,
        entries=entries,
        overall_status=overall,
        blockers=sorted(set(blockers)),
    )


def classify_topic_readiness(
    *,
    district: str,
    district_type: DistrictType,
    topic: BaseZoningTopic,
    section_ids: list[str],
    scope_fallback_used: bool,
    indexed: bool,
) -> tuple[TopicReadinessStatus, list[str]]:
    notes: list[str] = []
    if district_type == DistrictType.HISTORIC_BASE_ZONE and topic in {
        BaseZoningTopic.PRINCIPAL_PERMITTED_USES,
        BaseZoningTopic.CONDITIONAL_USES,
        BaseZoningTopic.BUILDING_HEIGHT,
        BaseZoningTopic.MAXIMUM_STORIES,
        BaseZoningTopic.SETBACKS,
        BaseZoningTopic.BUILDING_COVERAGE,
        BaseZoningTopic.PARKING,
        BaseZoningTopic.ACCESSORY_STRUCTURES,
    }:
        return TopicReadinessStatus.NOT_APPLICABLE, ["H is classified as a historic base zone, not a bulk/use table."]
    if topic in {BaseZoningTopic.HISTORIC_REQUIREMENTS, BaseZoningTopic.OVERLAY_REQUIREMENTS}:
        if district_type == DistrictType.HISTORIC_BASE_ZONE and topic == BaseZoningTopic.HISTORIC_REQUIREMENTS:
            return _scope_status(section_ids, scope_fallback_used, indexed)
        return TopicReadinessStatus.NOT_APPLICABLE, ["Topic applies only when a matching historic district or overlay is present."]
    if topic in {BaseZoningTopic.NONCONFORMING_USE, BaseZoningTopic.NONCONFORMING_STRUCTURE, BaseZoningTopic.NONCONFORMING_LOT}:
        return (
            TopicReadinessStatus.REQUIRES_PROJECT_DETAILS,
            [
                "Current Chapter 345 extraction has limited nonconforming-adjacent evidence, not a full property-specific nonconforming determination.",
                "Existing use, structure, lot, damage, abandonment, and permit history must be verified separately.",
            ],
        )
    if topic == BaseZoningTopic.ZONING_PERMIT:
        return (
            TopicReadinessStatus.BLOCKED_MISSING_SECTION,
            ["No standalone zoning-permit procedure section is indexed in the current Chapter 345 extraction."],
        )
    if topic == BaseZoningTopic.SITE_PLAN_REVIEW:
        return (
            TopicReadinessStatus.BLOCKED_MISSING_SECTION,
            ["Only scattered site-plan references are indexed; the controlling procedure section is not available as a scoped source."],
        )
    if topic == BaseZoningTopic.CONDITIONAL_USE_APPROVAL:
        return (
            TopicReadinessStatus.REQUIRES_PROJECT_DETAILS,
            ["District sections identify conditional uses, but conditional-use approval applicability depends on proposed use and board procedure facts."],
        )
    return _scope_status(section_ids, scope_fallback_used, indexed)


def _scope_status(
    section_ids: list[str],
    scope_fallback_used: bool,
    indexed: bool,
) -> tuple[TopicReadinessStatus, list[str]]:
    if not section_ids:
        return TopicReadinessStatus.BLOCKED_MISSING_SECTION, ["No scoped ordinance section is configured."]
    if scope_fallback_used:
        return TopicReadinessStatus.PARTIAL, ["Controlled fallback scope was used."]
    if not indexed:
        return TopicReadinessStatus.BLOCKED_MISSING_EVIDENCE, ["One or more scoped sections are not indexed."]
    return TopicReadinessStatus.READY, []


def _indexed_section_ids() -> set[str]:
    data = json.loads(LDO_PATH.read_text(encoding="utf-8"))
    sections = data.get("sections", [])
    return {str(section.get("section_id")) for section in sections if section.get("section_id")}
