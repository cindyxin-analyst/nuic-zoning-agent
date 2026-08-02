from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime, timezone
import os

from pydantic import BaseModel, ConfigDict, Field


class GoldenEvaluationSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    generated_at: datetime
    reviewed_case_count: int
    stale_case_count: int = 0
    false_verified_rate: float | None = None
    cross_zone_contamination_rate: float | None = None
    calculation_reproducibility: float | None = None
    citation_excerpt_integrity: float | None = None
    fixture_checksums_valid: bool = False


class GoldenGateReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    gate_version: str = "golden-gate-v1"
    environment: str
    buildable_concept_requested: bool
    gate_enabled: bool
    reviewed_case_count: int
    minimum_reviewed_cases: int
    evaluation_report_generated_at: datetime | None
    evaluation_report_max_age_hours: int
    thresholds_passed: bool
    fixture_checksums_valid: bool
    blocking_reasons: list[str] = Field(default_factory=list)
    decision: str


_LAST_GATE: ContextVar[GoldenGateReport | None] = ContextVar("last_golden_gate", default=None)
_SNAPSHOT: ContextVar[GoldenEvaluationSnapshot | None] = ContextVar("golden_snapshot", default=None)


def set_golden_evaluation_snapshot(value: GoldenEvaluationSnapshot | None) -> None:
    _SNAPSHOT.set(value)


def get_last_golden_gate_report() -> GoldenGateReport | None:
    return _LAST_GATE.get()


def evaluate_production_golden_gate(
    *, buildable_concept_requested: bool,
    now: datetime | None = None,
) -> GoldenGateReport:
    environment = os.getenv("NUIC_ENVIRONMENT", "development").casefold()
    if environment not in {"development", "test", "staging", "production"}:
        raise ValueError("Unsupported NUIC_ENVIRONMENT.")
    gate_enabled = os.getenv("NUIC_ENABLE_GOLDEN_EVALUATION_GATE", "0") == "1"
    minimum = int(os.getenv("NUIC_MIN_REVIEWED_GOLD_CASES", "20"))
    max_age = int(os.getenv("NUIC_GOLDEN_REPORT_MAX_AGE_HOURS", "24"))
    snapshot = _SNAPSHOT.get()
    reasons: list[str] = []
    required = environment == "production" and buildable_concept_requested
    current = now or datetime.now(timezone.utc)
    if required and not gate_enabled:
        reasons.append("GOLDEN_GATE_DISABLED")
    if required and snapshot is None:
        reasons.append("EVALUATION_REPORT_MISSING")
    if snapshot is not None:
        generated = snapshot.generated_at
        if generated.tzinfo is None:
            generated = generated.replace(tzinfo=timezone.utc)
        if (current - generated).total_seconds() > max_age * 3600:
            reasons.append("EVALUATION_REPORT_STALE")
        if snapshot.reviewed_case_count < minimum:
            reasons.append("INSUFFICIENT_REVIEWED_CASES")
        if snapshot.stale_case_count:
            reasons.append("REVIEWED_CASE_STALE")
        if snapshot.false_verified_rate not in {0, 0.0}:
            reasons.append("CRITICAL_FALSE_VERIFIED_RATE")
        if snapshot.cross_zone_contamination_rate not in {0, 0.0}:
            reasons.append("CROSS_ZONE_CONTAMINATION")
        if snapshot.calculation_reproducibility != 1.0:
            reasons.append("CALCULATION_NOT_REPRODUCIBLE")
        if snapshot.citation_excerpt_integrity != 1.0:
            reasons.append("CITATION_INTEGRITY_FAILURE")
        if not snapshot.fixture_checksums_valid:
            reasons.append("FIXTURE_CHECKSUM_MISMATCH")
    blocked = required and bool(reasons)
    report = GoldenGateReport(
        environment=environment,
        buildable_concept_requested=buildable_concept_requested,
        gate_enabled=gate_enabled,
        reviewed_case_count=snapshot.reviewed_case_count if snapshot else 0,
        minimum_reviewed_cases=minimum,
        evaluation_report_generated_at=snapshot.generated_at if snapshot else None,
        evaluation_report_max_age_hours=max_age,
        thresholds_passed=not reasons,
        fixture_checksums_valid=snapshot.fixture_checksums_valid if snapshot else False,
        blocking_reasons=reasons,
        decision="blocked" if blocked else "allowed",
    )
    _LAST_GATE.set(report)
    return report
