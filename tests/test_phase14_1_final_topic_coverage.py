from __future__ import annotations

import json
from pathlib import Path

from src.base_zoning_pipeline import answer_base_zoning_question, build_topic_request
from src.base_zoning_readiness import READINESS_TOPICS, build_base_zoning_readiness_matrix
from src.schemas.base_zoning import BaseZoningTopic, DistrictType, TopicReadinessStatus


def test_nonconforming_topics_are_not_reported_as_complete_property_determinations():
    answer = answer_base_zoning_question(base_zone="R-1", question="What can I build here?", top_k_per_topic=2)
    bundles = {bundle.topic: bundle for bundle in answer.topic_bundles}

    for topic in (BaseZoningTopic.NONCONFORMING_USE, BaseZoningTopic.NONCONFORMING_STRUCTURE):
        bundle = bundles[topic]
        assert bundle.readiness == TopicReadinessStatus.REQUIRES_PROJECT_DETAILS
        assert bundle.requires_project_details is True
        assert "property-specific nonconforming determination" in (bundle.answer or "")
        assert "CH345ZO_ARTVZODEST_S345-60SUZO" in bundle.request.allowed_section_ids


def test_zoning_permit_and_site_plan_are_blocked_when_controlling_sections_are_missing():
    answer = answer_base_zoning_question(base_zone="NC-1", question="What can I build here?", top_k_per_topic=2)
    bundles = {bundle.topic: bundle for bundle in answer.topic_bundles}

    assert bundles[BaseZoningTopic.ZONING_PERMIT].readiness == TopicReadinessStatus.BLOCKED_MISSING_SECTION
    assert "standalone zoning-permit procedure" in (bundles[BaseZoningTopic.ZONING_PERMIT].answer or "")
    assert bundles[BaseZoningTopic.SITE_PLAN_REVIEW].readiness == TopicReadinessStatus.BLOCKED_MISSING_SECTION
    assert "complete controlling site-plan procedure" in (bundles[BaseZoningTopic.SITE_PLAN_REVIEW].answer or "")


def test_conditional_uses_keep_district_evidence_but_approval_requires_project_details():
    district_evidence = build_topic_request(district="HC", topic=BaseZoningTopic.CONDITIONAL_USES)
    approval = build_topic_request(district="HC", topic=BaseZoningTopic.CONDITIONAL_USE_APPROVAL)
    answer = answer_base_zoning_question(base_zone="HC", question="What can I build here?", top_k_per_topic=2)
    bundles = {bundle.topic: bundle for bundle in answer.topic_bundles}

    assert "CH345ZO_ARTVZODEST_S345-47HCHICODI" in district_evidence.allowed_section_ids
    assert "CH345ZO_ARTVZODEST_S345-47HCHICODI" in approval.allowed_section_ids
    assert bundles[BaseZoningTopic.CONDITIONAL_USE_APPROVAL].readiness == TopicReadinessStatus.REQUIRES_PROJECT_DETAILS
    assert bundles[BaseZoningTopic.CONDITIONAL_USE_APPROVAL].requires_project_details is True


def test_h_district_is_classified_as_historic_base_zone_with_bulk_topics_not_applicable():
    matrix = build_base_zoning_readiness_matrix(districts=["H"], topics=READINESS_TOPICS)
    by_topic = {entry.topic: entry for entry in matrix.entries}

    assert by_topic[BaseZoningTopic.PRINCIPAL_PERMITTED_USES].readiness == TopicReadinessStatus.NOT_APPLICABLE
    assert by_topic[BaseZoningTopic.BUILDING_HEIGHT].readiness == TopicReadinessStatus.NOT_APPLICABLE
    assert by_topic[BaseZoningTopic.HISTORIC_REQUIREMENTS].readiness == TopicReadinessStatus.READY


def test_readiness_matrix_exposes_district_topic_statuses_and_blockers():
    matrix = build_base_zoning_readiness_matrix(districts=["R-1", "HC", "H"], topics=READINESS_TOPICS)
    assert matrix.document_id == "jersey_city_ldo"
    assert matrix.overall_status.value == "partial"
    assert any("zoning_permit" in blocker for blocker in matrix.blockers)
    assert any(entry.district == "R-1" and entry.topic == BaseZoningTopic.PARKING for entry in matrix.entries)


def test_phase14_completeness_manifest_records_remaining_official_source_blocks():
    manifest = json.loads(Path("data/phase14_ldo_completeness_manifest.json").read_text(encoding="utf-8"))

    assert manifest["coverage_status"] == "substantially_complete_official_procedure_source_blocked"
    assert manifest["section_families"]["zoning_permit"]["status"] == "blocked_missing_section"
    assert manifest["section_families"]["site_plan_review"]["status"] == "blocked_missing_section"
    assert manifest["section_families"]["nonconforming"]["status"] == "requires_project_details"


def test_h_district_registry_type_remains_explicit():
    data = json.loads(Path("data/base_zoning_districts.json").read_text(encoding="utf-8"))
    assert data["districts"]["H"]["district_type"] == DistrictType.HISTORIC_BASE_ZONE.value
