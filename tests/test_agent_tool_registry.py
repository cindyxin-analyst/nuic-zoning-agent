from __future__ import annotations

import json

import pytest

from src.agent.schemas import ToolName
from src.agent.tool_registry import CORE_TOOL_REGISTRY, ToolDefinition, ToolRegistry


def test_six_core_tools_are_unique_and_stable() -> None:
    assert [item.name for item in CORE_TOOL_REGISTRY.definitions] == [
        ToolName.RESOLVE_ADDRESS,
        ToolName.GET_PARCEL,
        ToolName.GET_ZONING,
        ToolName.GET_REGULATORY_DOCUMENTS,
        ToolName.EXTRACT_DEVELOPMENT_RULES,
        ToolName.CALCULATE_DEVELOPMENT_ENVELOPE,
    ]
    assert all(item.description for item in CORE_TOOL_REGISTRY.definitions)


def test_registry_exports_json_safe_schemas_without_callables() -> None:
    exported = CORE_TOOL_REGISTRY.export_schemas()
    encoded = json.dumps(exported)
    assert len(exported) == 6
    assert "input_schema" in encoded
    assert "function" not in encoded


def test_duplicate_tool_name_is_rejected() -> None:
    definition = CORE_TOOL_REGISTRY.definitions[0]
    with pytest.raises(ValueError, match="Duplicate"):
        ToolRegistry([definition, definition])
