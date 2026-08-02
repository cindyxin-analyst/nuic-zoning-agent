from src.evidence_retrieval import (
    ResolutionStatus,
    Topic,
    plan_question,
    retrieve_evidence_bundle,
)


def test_height_plan_cannot_drop_required_ontology_slots():
    plan = plan_question("How many stories are allowed?")
    topics = {slot.topic for slot in plan.required_slots}
    assert {
        Topic.MAX_STORIES, Topic.MAX_HEIGHT, Topic.HEIGHT_TIERS,
        Topic.MIN_LOT_AREA, Topic.BONUS_RULES, Topic.TRANSIT, Topic.CORNER,
        Topic.BUILDING_TYPE, Topic.ROOFTOP_EXCEPTIONS,
    } <= topics


def test_parking_plan_includes_dependencies():
    topics = {slot.topic for slot in plan_question("Are there parking requirements?").required_slots}
    assert {Topic.PARKING_MINIMUM, Topic.PARKING_MAXIMUM,
            Topic.PARKING_EXEMPTIONS, Topic.CURB_CUT,
            Topic.BICYCLE_PARKING, Topic.LOADING,
            Topic.STRUCTURED_PARKING} <= topics


def test_missing_first_pass_triggers_targeted_table_and_rejects_wrong_zone():
    calls = []

    def retrieve(stage, topic, query, context):
        calls.append((stage, topic))
        if stage == "second_pass_table" and topic is Topic.MAX_STORIES:
            return [
                {"chunk_id": "wrong", "document_id": "plan", "zone_id": "Zone 2",
                 "text": "8 stories", "table_title": "Table 1.1"},
                {"chunk_id": "right", "document_id": "plan", "zone_id": "Zone 1",
                 "text": "5 stories", "table_title": "Table 1.1", "page": 12},
            ]
        return []

    plan = plan_question("How many stories are allowed?")
    bundle = retrieve_evidence_bundle(
        {"controlling_document_ids": ["plan"], "zone_id": "Zone 1"},
        plan, retriever=retrieve,
    )
    stories = next(slot for slot in bundle.slots if slot.topic is Topic.MAX_STORIES)
    assert stories.status is ResolutionStatus.VERIFIED
    assert [item.evidence_id for item in stories.evidence] == ["right"]
    assert stories.evidence[0].page == 12
    assert ("second_pass_table", Topic.MAX_STORIES) in calls
