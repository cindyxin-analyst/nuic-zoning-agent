from __future__ import annotations

from collections.abc import Collection, Mapping

from src.validation.models import (
    ValidationCode,
    ValidationIssue,
    ValidationSeverity,
)


DERIVED_FIELD_DEPENDENCIES: dict[str, set[str]] = {
    "coverage_limited_footprint_sq_ft": {
        "lot_area_sqft",
        "max_lot_coverage_pct",
    },
    "preliminary_gross_envelope_sq_ft": {
        "coverage_limited_footprint_sq_ft",
        "max_stories",
    },
    "raw_estimated_unit_capacity": {
        "preliminary_gross_envelope_sq_ft",
        "planning_efficiency_pct",
        "average_unit_size_sq_ft",
    },
    "preliminary_unit_planning_estimate": {
        "raw_estimated_unit_capacity",
    },
}


def resolve_verified_derived_fields(
    *,
    candidate_fields: Collection[str],
    verified_fields: Collection[str],
    unverified_fields: Collection[str] = (),
    conflict_fields: Collection[str] = (),
    dependencies: Mapping[str, Collection[str]] = DERIVED_FIELD_DEPENDENCIES,
) -> tuple[set[str], list[ValidationIssue]]:
    """Recursively verify derived dependencies, detecting cycles and failing closed."""
    candidates = set(candidate_fields)
    verified = set(verified_fields)
    unverified = set(unverified_fields)
    conflicts = set(conflict_fields)
    resolved: set[str] = set()
    issues: list[ValidationIssue] = []
    issue_keys: set[tuple[ValidationCode, str]] = set()
    memo: dict[str, bool] = {}

    def add_issue(code: ValidationCode, field: str, dependency: str) -> None:
        key = (code, field)
        if key in issue_keys:
            return
        issue_keys.add(key)
        issues.append(
            ValidationIssue(
                code=code,
                severity=ValidationSeverity.CRITICAL,
                field_name=field,
                message=(
                    f"Derived field {field!r} cannot be verified because dependency "
                    f"{dependency!r} is not safe."
                ),
                remediation="Verify every direct and transitive input before reporting the derived value.",
                metadata={"dependency": dependency},
            )
        )

    def visit(field: str, path: tuple[str, ...]) -> bool:
        if field in memo:
            return memo[field]
        if field in path:
            cycle = " -> ".join((*path, field))
            add_issue(ValidationCode.DERIVED_FIELD_DEPENDENCY_CYCLE, field, cycle)
            memo[field] = False
            return False
        if field in conflicts:
            return False
        if field in unverified:
            return False
        if field not in dependencies:
            return field in verified
        if field not in candidates:
            memo[field] = False
            return False
        safe = True
        for dependency in sorted(dependencies[field]):
            if dependency in conflicts:
                add_issue(
                    ValidationCode.DERIVED_VALUE_DEPENDS_ON_CONFLICTING_INPUT,
                    field,
                    dependency,
                )
                safe = False
            elif not visit(dependency, (*path, field)):
                add_issue(
                    ValidationCode.DERIVED_VALUE_DEPENDS_ON_UNVERIFIED_INPUT,
                    field,
                    dependency,
                )
                safe = False
        memo[field] = safe
        if safe:
            resolved.add(field)
        return safe

    for candidate in sorted(candidates):
        visit(candidate, ())
    return resolved, issues
