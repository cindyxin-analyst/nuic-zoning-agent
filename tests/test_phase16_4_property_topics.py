from src.property_question_topics import PropertyQuestionTopic, classify_question_topics
from streamlit_app import _display


def _values(question: str) -> set[PropertyQuestionTopic]:
    return set(classify_question_topics(question))


def test_short_and_synonym_questions_map_deterministically():
    assert PropertyQuestionTopic.MAX_STORIES in _values("stories?")
    assert PropertyQuestionTopic.MAX_HEIGHT in _values("HOW TALL may it be!")
    assert {
        PropertyQuestionTopic.PARKING,
        PropertyQuestionTopic.BICYCLE_PARKING,
        PropertyQuestionTopic.ACCESS_RESTRICTIONS,
    } <= _values("parking")
    assert {
        PropertyQuestionTopic.OVERLAY,
        PropertyQuestionTopic.HISTORIC,
        PropertyQuestionTopic.APPLICABLE_DOCUMENTS,
    } <= _values("Are there overlay or historic restrictions?")
    assert {
        PropertyQuestionTopic.VARIANCE,
        PropertyQuestionTopic.DEVIATION,
        PropertyQuestionTopic.SITE_PLAN_REVIEW,
    } <= _values("variance needed")


def test_story_question_includes_tier_dependencies():
    topics = _values("How many stories are allowed?")
    assert {
        PropertyQuestionTopic.MAX_STORIES,
        PropertyQuestionTopic.MAX_HEIGHT,
        PropertyQuestionTopic.MIN_HEIGHT,
        PropertyQuestionTopic.LOT_AREA_DEPENDENCY,
        PropertyQuestionTopic.TRANSIT_BONUS_DEPENDENCY,
    } <= topics


def test_general_build_question_is_multi_topic():
    topics = classify_question_topics("What could I develop here?")
    assert len(topics) == len(PropertyQuestionTopic)
    assert len(topics) == len(set(topics))


def test_ui_display_never_emits_raw_document_dict_or_internal_amendment_code():
    assert _display({"document_id": "internal", "name": "Jackson Hill Plan"}) == "Jackson Hill Plan"
    assert _display(["Zone 1", "Historic District"]) == "Zone 1; Historic District"
    rendered = _display("amendment_relationship:internal")
    assert "amendment_relationship:" not in rendered
