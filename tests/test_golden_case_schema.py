from datetime import datetime, timezone

from src.golden_validation import GoldenCaseStatus, GoldenHumanReview


def test_golden_status_machine_and_human_marker():
    assert {item.value for item in GoldenCaseStatus} == {
        "draft", "in_review", "reviewed", "rejected", "stale"
    }
    review = GoldenHumanReview(
        reviewed=True, reviewer_id="planner-1", reviewed_at=datetime.now(timezone.utc)
    )
    assert review.reviewer_type == "human"
