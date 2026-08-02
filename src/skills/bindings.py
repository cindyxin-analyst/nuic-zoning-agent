from __future__ import annotations
from collections.abc import Callable
from typing import Any

LOGICAL_TOOL_NAMES = (
    "resolve_address", "get_parcel", "get_zoning", "get_regulatory_documents",
    "verify_document_applicability", "extract_development_rules",
    "validate_rule_assertions", "calculate_development_envelope",
    "build_approval_path", "generate_development_scenarios",
    "render_feasibility_report",
)

class SkillBindingError(RuntimeError): pass

class SkillBindingRegistry:
    def __init__(self, bindings: dict[str, Callable[[dict], Any]] | None = None):
        self._bindings = dict(bindings or {})
        if set(self._bindings)-set(LOGICAL_TOOL_NAMES): raise SkillBindingError("SKILL_BINDING_NOT_ALLOWED")
    def register(self, logical_name: str, function: Callable[[dict], Any]):
        if logical_name not in LOGICAL_TOOL_NAMES or not callable(function): raise SkillBindingError("SKILL_BINDING_NOT_ALLOWED")
        self._bindings[logical_name]=function
    def get(self, logical_name: str):
        if logical_name not in LOGICAL_TOOL_NAMES: raise SkillBindingError("SKILL_BINDING_NOT_ALLOWED")
        if logical_name not in self._bindings: raise SkillBindingError("SKILL_BINDING_MISSING")
        return self._bindings[logical_name]
    def actual_name(self, logical_name: str) -> str:
        fn=self.get(logical_name)
        return f"{fn.__module__}.{getattr(fn,'__qualname__',type(fn).__name__)}"
    def invoke(self, logical_name: str, context: dict) -> Any:
        try: return self.get(logical_name)(context)
        except SkillBindingError: raise
        except Exception as exc: raise SkillBindingError("SKILL_STEP_FAILED") from exc

SKILL_TOOL_SEQUENCE = {
    "zoning-feasibility": [
        "resolve_address","get_parcel","get_zoning","get_regulatory_documents",
        "verify_document_applicability","extract_development_rules",
        "validate_rule_assertions","calculate_development_envelope",
        "build_approval_path","generate_development_scenarios",
    ],
    "approval-roadmap": ["build_approval_path"],
    "development-scenario-analysis": ["generate_development_scenarios"],
    "feasibility-report": ["render_feasibility_report"],
}

def create_default_bindings(tools=None) -> SkillBindingRegistry:
    """Map logical names to existing typed services without domain duplication."""
    from src.agent.tools import AgentTools
    from src.agent.schemas import (
        CalculateDevelopmentEnvelopeToolInput, ExtractDevelopmentRulesToolInput,
        GetParcelToolInput, GetRegulatoryDocumentsToolInput, GetZoningToolInput,
        ResolveAddressToolInput, Coordinates,
    )
    from src.agent.feasibility_orchestrator import assess_document_coverage
    agent_tools=tools or AgentTools()

    def resolve_address(context):
        value=agent_tools.resolve_address(ResolveAddressToolInput(address=context["address"]))
        return {"address_result":value.address_result}
    def get_parcel(context):
        address=context["address_result"]
        value=agent_tools.get_parcel(GetParcelToolInput(normalized_address=address.normalized_address,coordinates=Coordinates(latitude=address.latitude,longitude=address.longitude)))
        return {"property_record":value.property_record}
    def get_zoning(context):
        value=agent_tools.get_zoning(GetZoningToolInput(property_record=context["property_record"]))
        return {"zoning_context":value.zoning_context}
    def get_documents(context):
        value=agent_tools.get_regulatory_documents(GetRegulatoryDocumentsToolInput(property_record=context["property_record"],zoning_context=context["zoning_context"]))
        return {"regulatory_documents":value}
    def verify_documents(context):
        value=assess_document_coverage(context["zoning_context"],context["regulatory_documents"])
        if not value.can_extract_rules: raise ValueError("SKILL_PREREQUISITE_UNRESOLVED")
        return {"document_coverage":value}
    def extract_rules(context):
        value=agent_tools.extract_development_rules(ExtractDevelopmentRulesToolInput(property_record=context["property_record"],zoning_context=context["zoning_context"],documents=context["regulatory_documents"]))
        return {"evidence_package":value.evidence_package,"zoning_rules":value.zoning_rules}
    def validate_assertions(context):
        rules=context.get("zoning_rules")
        if rules is None or not getattr(rules,"source_sections",None): raise ValueError("SKILL_PREREQUISITE_UNRESOLVED")
        return {"assertions_validated":True}
    def calculate_envelope(context):
        if context.get("story_limit_selection") is None: raise ValueError("SKILL_PREREQUISITE_UNRESOLVED")
        value=agent_tools.calculate_development_envelope(CalculateDevelopmentEnvelopeToolInput(property_record=context["property_record"],zoning_rules=context["zoning_rules"],story_limit_selection=context["story_limit_selection"]))
        return {"zoning_calculation":value.zoning_calculation}
    def unavailable(_context): raise ValueError("SKILL_PREREQUISITE_UNRESOLVED")

    return SkillBindingRegistry({
        "resolve_address":resolve_address,"get_parcel":get_parcel,"get_zoning":get_zoning,
        "get_regulatory_documents":get_documents,"verify_document_applicability":verify_documents,
        "extract_development_rules":extract_rules,"validate_rule_assertions":validate_assertions,
        "calculate_development_envelope":calculate_envelope,
        "build_approval_path":unavailable,"generate_development_scenarios":unavailable,
        "render_feasibility_report":unavailable,
    })
