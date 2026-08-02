from src.evaluation import GoldenCase, evaluate_golden_cases


def test_draft_is_not_used_for_formal_metrics():
    summary = evaluate_golden_cases(
        [GoldenCase(
            case_id="draft", address="1 Test", question="Q", expected_zone="R-1",
            expected_status="verified", group="base_zoning", status="draft",
        )],
        lambda _case: {"status": "verified"},
    )
    assert summary.reviewed_case_count == 0
    assert summary.metrics is None
    assert summary.threshold_evaluation_status == (
        "Insufficient human-reviewed gold cases for production threshold evaluation."
    )
