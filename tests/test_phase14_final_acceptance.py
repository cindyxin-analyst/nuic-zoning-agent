from __future__ import annotations

from src.base_zoning_pipeline import answer_base_zoning_question
from src.retrieval_scope import load_scope_registry


def test_base_zoning_uses_canonical_ldo_document_only():
    answer = answer_base_zoning_question(base_zone="HC", question="Can I build residential units or a mixed-use building here?", top_k_per_topic=2)
    assert answer.applicable_document_ids == ["jersey_city_ldo"]
    for bundle in answer.topic_bundles:
        assert bundle.request.document_id == "jersey_city_ldo"
        for item in bundle.evidence:
            assert item["document_id"] == "jersey_city_ldo"


def test_scope_registry_references_real_known_sections():
    registry = load_scope_registry()
    ldo = registry["documents"]["jersey_city_ldo"]
    known = set(ldo["known_section_ids"])
    for binding in ldo["context_bindings"].values():
        for sections in binding["question_scopes"].values():
            assert set(sections) <= known


def test_unresolved_currency_topics_have_null_valid_as_of():
    answer = answer_base_zoning_question(base_zone="R-1", question="What can I build here?", top_k_per_topic=1)
    for bundle in answer.topic_bundles:
        if bundle.reconciliation and not bundle.reconciliation["reconciliation_complete"]:
            assert bundle.reconciliation["valid_as_of"] is None
            assert bundle.reconciliation["audit_as_of"]
