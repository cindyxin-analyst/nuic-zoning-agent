from __future__ import annotations

from datetime import date, datetime, timezone

from src.planning_precedents.analysis import (
    derive_precedent_risk, precedent_is_not_by_right, summarize_precedent_patterns,
)
from src.planning_precedents.repository import (
    initialize_precedent_index, load_precedent_cases, search_precedent_fts,
    upsert_precedent_case,
)
from src.planning_precedents.similarity import find_similar_precedent_cases
from src.schemas.planning_precedent import (
    ApprovalCondition, PrecedentCase, PrecedentMatch, PrecedentReliefRequest,
)


def relief(name="height"):
    return PrecedentReliefRequest(
        relief_type=name, source_document_id="d", source_excerpt=name,
        verification_status="Verified",
    )


def case(case_id="c1", **updates):
    values = dict(
        case_id=case_id, case_number=case_id.upper(), municipality="Jersey City",
        address="1 Main St", block="1", lots=["2"], board_type="Planning Board",
        application_type="Site Plan", zoning_district="R-1",
        redevelopment_plan="Plan A", proposed_use=["residential"],
        lot_area_sqft=5000, lot_width_ft=50, lot_depth_ft=100,
        proposed_units=10, proposed_stories=4, proposed_height_ft=45,
        final_decision="Approved", final_decision_status="Verified Approved",
        extraction_status="Validated", extraction_confidence="high",
        decision_date=date.today(), indexed_at=datetime.now(timezone.utc),
    )
    values.update(updates)
    return PrecedentCase(**values)


def test_precedent_index_created(tmp_path):
    path = initialize_precedent_index(tmp_path / "precedents.sqlite3")
    assert path.is_file()


def test_precedent_fts_search(tmp_path):
    path = tmp_path / "p.sqlite3"
    upsert_precedent_case(case(), path)
    assert search_precedent_fts("residential", path) == ["c1"]


def test_structured_filters(tmp_path):
    path = tmp_path / "p.sqlite3"
    upsert_precedent_case(case(), path)
    upsert_precedent_case(case("c2", zoning_district="R-2"), path)
    assert [item.case_id for item in load_precedent_cases(path, filters={"zoning_district": "R-1"})] == ["c1"]


def test_duplicate_case_not_double_counted(tmp_path):
    path = tmp_path / "p.sqlite3"
    upsert_precedent_case(case(proposed_units=10), path)
    upsert_precedent_case(case(proposed_units=12), path)
    loaded = load_precedent_cases(path)
    assert len(loaded) == 1 and loaded[0].proposed_units == 12


def test_incremental_update_adds_final_resolution(tmp_path):
    path = tmp_path / "p.sqlite3"
    upsert_precedent_case(case(final_decision_status="Not Verified", extraction_status="Partially Validated"), path)
    assert load_precedent_cases(path) == []
    upsert_precedent_case(case(final_decision_status="Verified Approved"), path)
    assert len(load_precedent_cases(path)) == 1


def target():
    return {"lot_area_sqft": 5100, "lot_width_ft": 50, "lot_depth_ft": 100}


def scenario(**updates):
    values = {"application_type": "Site Plan", "board_type": "Planning Board",
              "proposed_use": ["residential"], "proposed_units": 10,
              "proposed_stories": 4, "proposed_height_ft": 45}
    values.update(updates); return values


def matches(cases):
    return find_similar_precedent_cases(
        target(), {"base_zone": "R-1", "redevelopment_plan": "Plan A"},
        scenario(), cases=cases,
    )


def test_similarity_prioritizes_same_rdp():
    result = matches([case("same"), case("other", redevelopment_plan="Plan B")])
    assert result[0].case_id == "same"


def test_similarity_prioritizes_same_zone():
    result = find_similar_precedent_cases(
        target(), {"base_zone": "R-1"}, scenario(),
        cases=[case("same", redevelopment_plan=None), case("other", zoning_district="R-2", redevelopment_plan=None)],
    )
    assert result[0].case_id == "same"


def test_similarity_uses_lot_area():
    result = matches([case("near", lot_area_sqft=5000), case("far", lot_area_sqft=50000)])
    assert result[0].case_id == "near"
    assert any("lot area" in reason for reason in result[0].similarity_reasons)


def test_similarity_uses_relief_type():
    target_scenario = scenario(relief_types=["height"])
    result = find_similar_precedent_cases(
        target(), {"base_zone": "R-1", "redevelopment_plan": "Plan A"}, target_scenario,
        cases=[case("relief", requested_variances=[relief()]), case("none")],
    )
    assert result[0].case_id == "relief"


def test_similarity_score_explainable():
    result = matches([case()])[0]
    assert result.similarity_reasons
    assert all("+" in reason for reason in result.similarity_reasons)


def test_similarity_order_deterministic():
    first = [item.case_id for item in matches([case("b"), case("a")])]
    second = [item.case_id for item in matches([case("a"), case("b")])]
    assert first == second == ["a", "b"]


def test_unverified_cases_excluded_by_default():
    result = matches([case("verified"), case("unverified", final_decision_status="Not Verified")])
    assert [item.case_id for item in result] == ["verified"]


def test_variance_precedent_not_treated_as_by_right():
    match = matches([case(requested_variances=[relief()])])[0]
    assert precedent_is_not_by_right(match)


def test_precedent_risk_no_probability():
    risk = derive_precedent_risk({}, matches([case("a"), case("b")]))
    assert risk in {"Lower Precedent Risk", "Moderate Precedent Risk",
                    "Higher Precedent Risk", "Insufficient Precedent Data"}
    assert "%" not in risk


def test_small_sample_warning():
    summary = summarize_precedent_patterns(matches([case()]))
    assert "Limited sample size." in summary.data_limitations


def test_precedent_summary_patterns():
    items = matches([
        case("a", requested_variances=[relief("height")]),
        case("b", requested_variances=[relief("height")]),
    ])
    assert summarize_precedent_patterns(items).common_variances == ["height"]


def test_common_conditions_deduplicated():
    condition = ApprovalCondition(
        condition_text="Revise landscaping", source_document_id="r",
        source_excerpt="Revise landscaping", verification_status="Verified",
    )
    summary = summarize_precedent_patterns(matches([
        case("a", approval_conditions=[condition]), case("b", approval_conditions=[condition]),
    ]))
    assert summary.common_approval_conditions == ["Revise landscaping"]


def test_denied_case_counted_correctly():
    summary = summarize_precedent_patterns(matches([
        case("a"), case("b", final_decision="Denied", final_decision_status="Verified Denied"),
    ]))
    assert summary.denied_cases == 1


def test_superseded_case_not_counted():
    result = matches([case("old", superseded=True), case("current")])
    assert [item.case_id for item in result] == ["current"]
