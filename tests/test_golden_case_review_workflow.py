from src.golden_validation import (
    GoldenCaseCategory, GoldenCaseStatus, ProductionGoldenCounts,
    ProductionGoldenCase, count_golden_cases,
)


def test_only_explicit_reviewed_status_is_counted():
    base = dict(
        address="1 Test St", question="How many stories?", category=GoldenCaseCategory.BASE_ZONING,
        parcel={"block": "1", "lot": "1"}, expected_documents=[], expected_zone={
            "document_id": "x", "zone_id": "R-1"
        }, expected_findings=[], expected_final_status="unresolved", human_review={},
    )
    cases = [
        ProductionGoldenCase(case_id="draft", status=GoldenCaseStatus.DRAFT, **base),
        ProductionGoldenCase(case_id="reviewed", status=GoldenCaseStatus.REVIEWED, **base),
    ]
    assert count_golden_cases(cases) == ProductionGoldenCounts(
        reviewed_case_count=1, draft_case_count=1
    )
