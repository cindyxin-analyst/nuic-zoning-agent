from __future__ import annotations

import json
from pathlib import Path

from src.base_zoning_pipeline import answer_base_zoning_question


ROOT = Path(__file__).resolve().parents[1]


def test_required_production_addresses_get_base_zoning_answers():
    fixtures = json.loads(
        (ROOT / "data/production_audit_fixtures/phase14_base_zoning_addresses.json").read_text(encoding="utf-8")
    )["cases"]
    for key in ["r1", "r2", "r3", "r4", "nc1", "historic"]:
        fixture = fixtures[key]
        answer = answer_base_zoning_question(
            base_zone=fixture["base_zone"],
            question="What can I build here?",
            address=fixture["input_address"],
            historic_district=fixture.get("historic_district"),
            top_k_per_topic=2,
        )
        assert answer.address == fixture["input_address"]
        assert answer.applicable_document_ids == ["jersey_city_ldo"]
        assert len(answer.topic_bundles) >= 5
        assert any(bundle.evidence for bundle in answer.topic_bundles)


def test_partial_unresolved_topic_does_not_clear_other_topic_evidence():
    answer = answer_base_zoning_question(base_zone="R-1", question="What can I build here?", top_k_per_topic=2)
    statuses = {bundle.topic.value: bundle.answer_status for bundle in answer.topic_bundles}
    evidence_counts = {bundle.topic.value: len(bundle.evidence) for bundle in answer.topic_bundles}
    assert any(status.startswith("partial") or status.startswith("unresolved") for status in statuses.values())
    assert any(count > 0 for count in evidence_counts.values())
