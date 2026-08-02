from pathlib import Path
from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode, UnifiedAnswerStatus

def _answer(address,question): return answer_property_question(address=address,question=question,resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,top_k_per_topic=4)
def test_jackson_broad_answer_contains_structured_rules_and_claims():
    response=_answer("127-129 Warner Ave, Jersey City, NJ","What can I build here?")
    assert response.answer_status is UnifiedAnswerStatus.PARTIALLY_ANSWERED
    assert response.answer_claims and "no source-supported answer claims" not in response.answer
    topics={rule.topic.value for rule in response.rdp_development_rules}
    assert {"maximum_building_height","maximum_stories","minimum_front_yard","minimum_side_yard","minimum_rear_yard","floor_area_ratio","residential_density"} <= topics
    assert all(claim.source_indexes and claim.citation_numbers for claim in response.answer_claims)
    assert all(claim.claim_generation_method in {"structured_rdp_rule","deterministic_rdp_extractive"} for claim in response.answer_claims)
def test_journal_zone3_height_has_numeric_rules_and_correct_sources():
    response=_answer("2859 Kennedy Blvd, Jersey City, NJ","What is the maximum building height?")
    assert any(rule.units=="feet" and rule.normalized_value for rule in response.rdp_development_rules)
    assert all(rule.zone_scope=="Zone 3 - Commercial Center" for rule in response.rdp_development_rules)
    assert all("Zone 1" not in source.display_locator and "Zone 2" not in source.display_locator for source in response.supporting_sources)
def test_sources_are_claim_driven_and_amendment_is_excluded():
    response=_answer("127-129 Warner Ave, Jersey City, NJ","What can I build here?")
    used={index for claim in response.answer_claims for index in claim.source_indexes}
    assert all(used.intersection(source.source_indexes) for source in response.supporting_sources)
    assert all(source.document_id!="jackson_hill_p2023_0090" for source in response.supporting_sources)
    assert [source.citation_number for source in response.supporting_sources]==list(range(1,len(response.supporting_sources)+1))
def test_streamlit_has_evidence_only_development_standards():
    source=Path("streamlit_app.py").read_text(encoding="utf-8")
    assert "Development Standards" in source and 'if rule["topic"] in labels and rule.get("value")' in source
    assert '_source_link("Open Official Source"' not in source
