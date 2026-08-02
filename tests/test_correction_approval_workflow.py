from datetime import datetime, timezone

import pytest

from src.evidence_validation import (
    CorrectionApprovalRecord, CorrectionApprovalStore, CorrectionStatus,
    transition_correction,
)


def _record(**updates):
    payload = dict(
        correction_id="corr-1",
        submitted_by="reporter",
        document_id="plan",
        finding_id="finding-1",
        source_page=12,
        zone_id="Zone 1",
        proposed_change={"value": 5},
        before_value={"value": 4},
        correction_reason="Correct table row mapping.",
        affected_finding_ids=["finding-1"],
        affected_golden_cases=["case-1"],
    )
    payload.update(updates)
    return CorrectionApprovalRecord(**payload)


def test_feedback_cannot_jump_directly_to_published():
    with pytest.raises(ValueError, match="Invalid correction transition"):
        transition_correction(_record(), CorrectionStatus.PUBLISHED)


def test_approval_requires_official_evidence_reviewer_and_golden_rerun():
    record = _record(status="evidence_checked")
    with pytest.raises(ValueError, match="approval requirements"):
        transition_correction(record, CorrectionStatus.APPROVED)


def test_complete_workflow_is_append_only_and_rollbackable(tmp_path):
    store = CorrectionApprovalStore(tmp_path / "corrections.jsonl")
    record = _record()
    store.append(record)
    record = transition_correction(record, CorrectionStatus.TRIAGED)
    store.append(record)
    record = record.model_copy(update={
        "status": CorrectionStatus.EVIDENCE_CHECKED,
        "official_source_verified": True,
        "adoption_currentness_verified": True,
        "reviewed_by": "planner-1",
        "golden_cases_rerun": True,
    })
    store.append(record)
    record = transition_correction(
        record, CorrectionStatus.APPROVED,
        at=datetime(2026, 7, 28, tzinfo=timezone.utc),
    )
    store.append(record)
    assert store.production_records() == []
    record = record.model_copy(update={"rollback_reference": "registry-v-before-corr-1"})
    record = transition_correction(record, CorrectionStatus.PUBLISHED)
    store.append(record)
    assert store.production_records() == [record]
    rolled_back = transition_correction(record, CorrectionStatus.ROLLED_BACK)
    store.append(rolled_back)
    assert store.production_records() == []
    assert len(store.history("corr-1")) == 6
