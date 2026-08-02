from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.document_resolver import normalize_lookup_key


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCOPE_REGISTRY = PROJECT_ROOT / "data" / "retrieval_scope_registry.json"


class RetrievalScopeError(Exception):
    """Raised when a configured section scope is invalid or unavailable."""


class RetrievalScope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    requested_zone: str | None = None
    question_category: str
    allowed_section_ids: list[str] = Field(default_factory=list)
    scope_fallback_used: bool = False
    scope_diagnostics: list[str] = Field(default_factory=list)


def load_scope_registry(path: str | Path = DEFAULT_SCOPE_REGISTRY) -> dict[str, Any]:
    resolved = Path(path)
    data = json.loads(resolved.read_text(encoding="utf-8"))
    if not isinstance(data.get("documents"), dict):
        raise RetrievalScopeError("Scope registry requires a documents object.")
    for document_id, entry in data["documents"].items():
        known = set(entry.get("known_section_ids", []))
        for binding in entry.get("context_bindings", {}).values():
            values = list(binding.get("general_sections", []))
            for scoped in binding.get("question_scopes", {}).values():
                values.extend(scoped)
            unknown = set(values) - known
            if unknown:
                raise RetrievalScopeError(
                    f"Scope for '{document_id}' references unknown sections: {sorted(unknown)}"
                )
    return data


def resolve_retrieval_scope(
    *, document_id: str, context_name: str | None, question_category: str,
    registry: dict[str, Any] | None = None,
) -> RetrievalScope:
    data = registry or load_scope_registry()
    entry = data["documents"].get(document_id)
    if not entry:
        return RetrievalScope(
            document_id=document_id, requested_zone=context_name,
            question_category=question_category, scope_fallback_used=True,
            scope_diagnostics=["document_scope_not_registered"],
        )
    aliases = {normalize_lookup_key(k): v for k, v in entry.get("context_aliases", {}).items()}
    key = aliases.get(normalize_lookup_key(context_name), normalize_lookup_key(context_name))
    binding = entry.get("context_bindings", {}).get(key)
    if not binding:
        return RetrievalScope(
            document_id=document_id, requested_zone=context_name,
            question_category=question_category, scope_fallback_used=True,
            scope_diagnostics=["context_scope_not_registered"],
        )
    question_scopes = binding.get("question_scopes", {})
    selected = question_scopes.get(question_category)
    fallback = selected is None
    sections = [*binding.get("general_sections", []), *(selected or binding.get("fallback_sections", []))]
    return RetrievalScope(
        document_id=document_id, requested_zone=str(key), question_category=question_category,
        allowed_section_ids=list(dict.fromkeys(sections)), scope_fallback_used=fallback,
        scope_diagnostics=["controlled_context_fallback"] if fallback else [],
    )
