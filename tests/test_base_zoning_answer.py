from __future__ import annotations

from src.base_zoning_pipeline import answer_base_zoning_question


def test_base_zoning_answer_serializes_with_traceability_and_no_internal_scores():
    answer = answer_base_zoning_question(base_zone="NC-1", question="Can I build residential units or a mixed-use building here?", top_k_per_topic=2)
    payload = answer.model_dump(mode="json")
    assert payload["district"] == "NC-1"
    assert payload["applicable_document_ids"] == ["jersey_city_ldo"]
    assert payload["topic_bundles"]
    assert "raw_score" not in str(payload)
    assert "internal_score" not in str(payload)


def test_procedure_topic_does_not_promise_discretionary_approval():
    answer = answer_base_zoning_question(base_zone="R-1", question="What can I build here?", top_k_per_topic=1)
    procedure = next(bundle for bundle in answer.topic_bundles if bundle.topic.value == "procedures")
    assert procedure.answer_status in {
        "answered_with_evidence",
        "partial_controlled_fallback",
        "partial_currency_unresolved",
        "unresolved_no_evidence",
    }
