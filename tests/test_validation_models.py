from __future__ import annotations

from src.validation import (
    ValidationCheck,
    ValidationCode,
    ValidationIssue,
    ValidationResult,
    ValidationSeverity,
    ValidationStatus,
)


def test_validation_models_use_independent_default_containers() -> None:
    first = ValidationIssue(
        code=ValidationCode.LOT_AREA_MISSING,
        severity=ValidationSeverity.ERROR,
        message="missing",
    )
    second = ValidationIssue(
        code=ValidationCode.LOT_AREA_MISSING,
        severity=ValidationSeverity.ERROR,
        message="missing",
    )
    first.metadata["x"] = 1
    first.source_document_ids.append("doc")
    assert second.metadata == {}
    assert second.source_document_ids == []


def test_validation_result_serializes_stably() -> None:
    issue = ValidationIssue(
        code=ValidationCode.PARCEL_NOT_FOUND,
        severity=ValidationSeverity.CRITICAL,
        message="parcel missing",
    )
    result = ValidationResult(
        status=ValidationStatus.FAILED,
        report_generation_allowed=False,
        checks=[ValidationCheck(name="parcel", passed=False, blocking=True, issues=[issue])],
        issues=[issue],
        blocking_issue_count=1,
        warning_count=0,
    )
    assert result.model_dump()["validation_version"] == "phase11-v1"
    assert '"PARCEL_NOT_FOUND"' in result.model_dump_json()
