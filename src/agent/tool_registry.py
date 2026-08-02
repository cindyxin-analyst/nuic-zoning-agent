from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from src.agent.schemas import (
    CalculateDevelopmentEnvelopeToolInput,
    CalculateDevelopmentEnvelopeToolOutput,
    ExtractDevelopmentRulesToolInput,
    ExtractDevelopmentRulesToolOutput,
    GetParcelToolInput,
    GetParcelToolOutput,
    GetRegulatoryDocumentsToolInput,
    GetRegulatoryDocumentsToolOutput,
    GetZoningToolInput,
    GetZoningToolOutput,
    ResolveAddressToolInput,
    ResolveAddressToolOutput,
    ToolName,
)


class ToolDefinition(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, extra="forbid")
    name: ToolName
    description: str = Field(min_length=1)
    input_model: type[BaseModel]
    output_model: type[BaseModel]

    def export_schema(self) -> dict[str, object]:
        """Export provider-neutral, JSON-safe input and output schemas."""
        return {
            "name": self.name.value,
            "description": self.description,
            "input_schema": self.input_model.model_json_schema(),
            "output_schema": self.output_model.model_json_schema(),
        }


class ToolRegistry:
    """Immutable-order registry for the six core Phase 10 tools."""

    def __init__(self, definitions: list[ToolDefinition]) -> None:
        names = [definition.name for definition in definitions]
        if len(names) != len(set(names)):
            raise ValueError("Duplicate tool names are not allowed.")
        self._definitions = tuple(definitions)

    @property
    def definitions(self) -> tuple[ToolDefinition, ...]:
        return self._definitions

    def export_schemas(self) -> list[dict[str, object]]:
        """Return schemas in deterministic registry order."""
        return [definition.export_schema() for definition in self._definitions]


CORE_TOOL_REGISTRY = ToolRegistry(
    [
        ToolDefinition(name=ToolName.RESOLVE_ADDRESS, description="Resolve an address to normalized coordinates.", input_model=ResolveAddressToolInput, output_model=ResolveAddressToolOutput),
        ToolDefinition(name=ToolName.GET_PARCEL, description="Resolve coordinates to an authoritative parcel record.", input_model=GetParcelToolInput, output_model=GetParcelToolOutput),
        ToolDefinition(name=ToolName.GET_ZONING, description="Resolve official zoning context for parcel geometry.", input_model=GetZoningToolInput, output_model=GetZoningToolOutput),
        ToolDefinition(name=ToolName.GET_REGULATORY_DOCUMENTS, description="Resolve applicable official documents from the registry.", input_model=GetRegulatoryDocumentsToolInput, output_model=GetRegulatoryDocumentsToolOutput),
        ToolDefinition(name=ToolName.EXTRACT_DEVELOPMENT_RULES, description="Retrieve evidence and extract validated structured zoning rules.", input_model=ExtractDevelopmentRulesToolInput, output_model=ExtractDevelopmentRulesToolOutput),
        ToolDefinition(name=ToolName.CALCULATE_DEVELOPMENT_ENVELOPE, description="Apply deterministic Phase 8 envelope calculations.", input_model=CalculateDevelopmentEnvelopeToolInput, output_model=CalculateDevelopmentEnvelopeToolOutput),
    ]
)
