from datetime import datetime, timezone

from src.golden_gate import (
    GoldenEvaluationSnapshot, evaluate_production_golden_gate,
    set_golden_evaluation_snapshot,
)


def test_production_gate_blocks_insufficient_reviewed_cases(monkeypatch):
    monkeypatch.setenv("NUIC_ENVIRONMENT", "production")
    monkeypatch.setenv("NUIC_ENABLE_GOLDEN_EVALUATION_GATE", "1")
    monkeypatch.setenv("NUIC_MIN_REVIEWED_GOLD_CASES", "20")
    set_golden_evaluation_snapshot(GoldenEvaluationSnapshot(
        generated_at=datetime.now(timezone.utc), reviewed_case_count=0,
        fixture_checksums_valid=True, false_verified_rate=0,
        cross_zone_contamination_rate=0, calculation_reproducibility=1,
        citation_excerpt_integrity=1,
    ))
    report = evaluate_production_golden_gate(buildable_concept_requested=True)
    assert report.decision == "blocked"
    assert "INSUFFICIENT_REVIEWED_CASES" in report.blocking_reasons


def test_shadow_only_does_not_require_gate(monkeypatch):
    monkeypatch.setenv("NUIC_ENVIRONMENT", "production")
    monkeypatch.delenv("NUIC_ENABLE_GOLDEN_EVALUATION_GATE", raising=False)
    set_golden_evaluation_snapshot(None)
    assert evaluate_production_golden_gate(
        buildable_concept_requested=False
    ).decision == "allowed"
