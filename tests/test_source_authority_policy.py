from datetime import date, datetime, timezone

import pytest

from src.source_policy import resolve_controlling_authority


def _record(document_id="plan", **updates):
    data = {
        "document_id": document_id,
        "authority_rank": 1,
        "authority_type": "redevelopment_plan",
        "adoption_status": "adopted",
        "effective_date": date(2020, 1, 1),
        "adoption_identifier": "Ord. 20-001",
        "currency_verified": True,
        "currency_verified_at": datetime.now(timezone.utc),
    }
    data.update(updates)
    return data


@pytest.mark.parametrize(
    ("updates", "reason"),
    [
        ({"authority_type": "proposed_amendment", "adoption_status": "proposed"},
         "proposed_not_controlling"),
        ({"superseded_by": "consolidated"}, "superseded_source"),
        ({"zone_ids": ["Zone 2"]}, "wrong_zone"),
        ({"subdistrict_ids": ["North"]}, "wrong_subdistrict"),
        ({"block_lots": ["100/1"]}, "wrong_block_lot"),
        ({"authority_type": "definition_only_amendment"},
         "definition_amendment_out_of_scope"),
        ({"authority_type": "adopted_amendment", "amendment_scope": ["definitions"]},
         "amendment_topic_out_of_scope"),
    ],
)
def test_inapplicable_sources_are_rejected(updates, reason):
    decision = resolve_controlling_authority(
        [_record(**updates)],
        {"topic": "max_stories", "zone_id": "Zone 1",
         "subdistrict_id": "South", "block_lot": "200/2"},
    )
    assert reason in decision.rejected_document_reasons["plan"]
    assert decision.status != "verified"


def test_consolidated_plan_prevents_double_application():
    decision = resolve_controlling_authority(
        [
            _record("consolidated", authority_type="consolidated_plan",
                    consolidated_amendment_ids=["amendment"]),
            _record("amendment", authority_type="adopted_amendment",
                    amended_document_id="old", amendment_scope=["max_stories"]),
        ],
        {"topic": "max_stories", "zone_id": "Zone 1"},
    )
    assert decision.controlling_document_ids == ["consolidated"]
    assert "already_in_consolidated_plan" in decision.rejected_document_reasons["amendment"]


def test_unknown_currentness_requires_review():
    decision = resolve_controlling_authority(
        [_record(adoption_status="unknown", currency_verified=False)],
        {"topic": "max_stories"},
    )
    assert decision.status == "requires_human_review"
    assert decision.human_review_required


def test_unrelated_newer_amendment_does_not_override_bulk():
    decision = resolve_controlling_authority(
        [
            _record("plan", authority_rank=2),
            _record("new-amendment", authority_type="adopted_amendment",
                    amendment_scope=["definitions"], effective_date=date(2026, 1, 1)),
        ],
        {"topic": "max_stories"},
    )
    assert decision.controlling_document_ids == ["plan"]


def test_conflicting_adopted_documents_fail_closed():
    decision = resolve_controlling_authority(
        [_record("plan-a"), _record("plan-b")],
        {"topic": "max_stories"},
    )
    assert decision.status == "conflicting_sources"
    assert decision.human_review_required
