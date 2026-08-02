from src.evidence_shadow import (
    get_last_shadow_difference, run_shadow_comparison,
)


class Slot:
    def __init__(self, topic, status, evidence=()):
        self.topic = type("Topic", (), {"value": topic})()
        self.status = type("Status", (), {"value": status})()
        self.evidence = list(evidence)


class Bundle:
    slots = [Slot("max_stories", "verified")]
    completeness = 1
    plan = type("Plan", (), {"completeness_threshold": 0.8})()


def test_shadow_agreement_is_internal():
    result = run_shadow_comparison(
        legacy_status="verified", legacy_topics={"max_stories": {
            "status": "verified", "values": [], "citations": []
        }},
        new_engine=lambda: Bundle(),
    )
    assert result.new_engine_error is None
    assert get_last_shadow_difference() == result


def test_shadow_exception_does_not_escape():
    def fail():
        raise RuntimeError("new engine failed")
    result = run_shadow_comparison(
        legacy_status="partially_answered", legacy_topics={}, new_engine=fail
    )
    assert result.legacy_status == "partially_answered"
    assert result.new_status == "error"
    assert "RuntimeError" in result.new_engine_error
