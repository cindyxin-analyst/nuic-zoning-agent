from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from src.schemas.uncodified_ordinances import (
    DefinitionDependencyAnalysisStatus,
    DefinitionDependencyResult,
    DefinitionTermImpact,
    DependencyResult,
    OrdinanceCodeImpact,
    UncodifiedOrdinanceRecord,
)


REGISTRY_PATH = Path("data/assertion_dependency_registry.json")


TERM_ALIASES = {
    "restaurant": "restaurant",
    "restaurant category one": "restaurant_category_one",
    "category one restaurant": "restaurant_category_one",
    "restaurant category 1": "restaurant_category_one",
    "restaurant category two": "restaurant_category_two",
    "category two restaurant": "restaurant_category_two",
    "restaurant category 2": "restaurant_category_two",
    "restaurant category three": "restaurant_category_three",
    "category three restaurant": "restaurant_category_three",
    "restaurant category 3": "restaurant_category_three",
    "parking space": "parking_space",
    "dwelling unit": "dwelling_unit",
}


def normalize_definition_term(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()
    return TERM_ALIASES.get(normalized, normalized.replace(" ", "_"))


@lru_cache(maxsize=1)
def load_assertion_dependency_registry(path: str = str(REGISTRY_PATH)) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))["assertion_types"]


def resolve_definition_dependency(
    ordinance: UncodifiedOrdinanceRecord,
    *,
    assertion_type: str,
    registry: dict | None = None,
) -> DependencyResult:
    definitions = registry if registry is not None else load_assertion_dependency_registry()
    assertion = definitions.get(assertion_type)
    affected = [
        item.canonical_term for item in ordinance.impact.affected_definition_terms
    ]
    if assertion is None:
        return _result(
            ordinance,
            assertion_type,
            DefinitionDependencyResult.DEPENDENCY_UNKNOWN,
            affected,
            [],
            "assertion_type_missing_from_dependency_registry",
        )
    dependencies = list(assertion.get("definition_dependencies") or [])
    if ordinance.impact.dependency_analysis_status is DefinitionDependencyAnalysisStatus.UNRESOLVED:
        return _result(
            ordinance,
            assertion_type,
            DefinitionDependencyResult.DEPENDENCY_UNKNOWN,
            affected,
            dependencies,
            "ordinance_definition_dependency_analysis_unresolved",
        )
    if not affected:
        return _result(
            ordinance,
            assertion_type,
            DefinitionDependencyResult.NO_DEPENDENCY,
            affected,
            dependencies,
            "ordinance_does_not_modify_definition_terms",
        )
    if set(affected) & set(dependencies):
        return _result(
            ordinance,
            assertion_type,
            DefinitionDependencyResult.DIRECT_DEPENDENCY,
            affected,
            dependencies,
            "ordinance_modifies_definition_required_by_assertion",
        )
    rule_categories = set(assertion.get("rule_categories") or [])
    ordinance_categories = set(ordinance.impact.affected_question_categories)
    if rule_categories & ordinance_categories and dependencies:
        return _result(
            ordinance,
            assertion_type,
            DefinitionDependencyResult.INDIRECT_DEPENDENCY,
            affected,
            dependencies,
            "ordinance_modifies_auxiliary_definition_in_assertion_rule_category",
        )
    return _result(
        ordinance,
        assertion_type,
        DefinitionDependencyResult.NO_DEPENDENCY,
        affected,
        dependencies,
        "definition_terms_do_not_intersect_assertion_dependencies",
    )


def classify_definition_text(text: str, *, source_locator: str) -> tuple[list[DefinitionTermImpact], DefinitionDependencyAnalysisStatus]:
    impacts: list[DefinitionTermImpact] = []
    patterns = [
        ("add", r"\badd(?:ing)?(?:\s+a\s+new)?\s+definition\s+(?:of|for)\s+['\"]?([^'\".;]+)"),
        ("modify", r"\bamend(?:ing)?\s+(?:the\s+)?definition\s+(?:of|for)\s+['\"]?([^'\".;]+)"),
        ("replace", r"\breplac(?:e|ing)\s+(?:the\s+)?definition\s+(?:of|for)\s+['\"]?([^'\".;]+)"),
        ("delete", r"\bdelet(?:e|ing)\s+(?:the\s+)?definition\s+(?:of|for)\s+['\"]?([^'\".;]+)"),
    ]
    for operation, pattern in patterns:
        for match in re.finditer(pattern, text, re.I):
            source_term = match.group(1).strip(" :")
            impacts.append(DefinitionTermImpact(
                canonical_term=normalize_definition_term(source_term),
                source_term=source_term,
                source_locator=source_locator,
                operation=operation,
            ))
    if impacts:
        return impacts, DefinitionDependencyAnalysisStatus.RESOLVED
    if re.search(r"\b345-6\b|definitions?", text, re.I):
        return [], DefinitionDependencyAnalysisStatus.UNRESOLVED
    return [], DefinitionDependencyAnalysisStatus.NOT_APPLICABLE


def with_definition_impacts(impact: OrdinanceCodeImpact, text: str, *, source_locator: str) -> OrdinanceCodeImpact:
    terms, status = classify_definition_text(text, source_locator=source_locator)
    values = impact.model_dump()
    values["affected_definition_terms"] = [item.model_dump() for item in terms]
    values["modified_definition_terms"] = [
        item.model_dump() for item in terms if item.operation.value in {"modify", "replace", "rename"}
    ]
    values["added_definition_terms"] = [
        item.model_dump() for item in terms if item.operation.value == "add"
    ]
    values["deleted_definition_terms"] = [
        item.model_dump() for item in terms if item.operation.value == "delete"
    ]
    values["dependency_analysis_status"] = status.value
    if status is DefinitionDependencyAnalysisStatus.UNRESOLVED:
        reasons = set(values.get("unresolved_reasons") or [])
        reasons.add("definition_dependency_unresolved")
        values["unresolved_reasons"] = sorted(reasons)
    return OrdinanceCodeImpact.model_validate(values)


def _result(
    ordinance: UncodifiedOrdinanceRecord,
    assertion_type: str,
    result: DefinitionDependencyResult,
    affected: list[str],
    dependencies: list[str],
    diagnostic: str,
) -> DependencyResult:
    return DependencyResult(
        ordinance_id=ordinance.ordinance_id,
        ordinance_number=ordinance.ordinance_number,
        assertion_type=assertion_type,
        result=result,
        affected_definition_terms=affected,
        assertion_definition_dependencies=dependencies,
        diagnostic=diagnostic,
    )
