from __future__ import annotations

from src.base_zoning_pipeline import decompose_base_zoning_question
from src.schemas.base_zoning import BaseZoningTopic


def test_what_can_i_build_decomposes_into_multiple_independent_topics():
    plan = decompose_base_zoning_question("What can I build here?", district="R-2")
    assert plan.intent == "development_potential"
    for topic in [
        BaseZoningTopic.PRINCIPAL_PERMITTED_USES,
        BaseZoningTopic.BUILDING_HEIGHT,
        BaseZoningTopic.PARKING,
        BaseZoningTopic.ACCESSORY_STRUCTURES,
        BaseZoningTopic.PROCEDURES,
    ]:
        assert topic in plan.topic_categories
    assert len(plan.subquestions) == len(plan.topic_categories)


def test_historic_context_adds_historic_topic_without_dropping_base_topics():
    plan = decompose_base_zoning_question("What can I build here?", district="H", historic=True)
    assert BaseZoningTopic.HISTORIC_REQUIREMENTS in plan.topic_categories
    assert BaseZoningTopic.PRINCIPAL_PERMITTED_USES in plan.topic_categories
