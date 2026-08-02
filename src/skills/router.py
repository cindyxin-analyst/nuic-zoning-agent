from __future__ import annotations
from src.skills.models import SkillRoute

class RuntimeSkillRouter:
    """Deterministic routing layered on the existing conversation vocabulary."""
    _routes = (
        ("feasibility-report", ("feasibility report", "report", "memo", "architect brief", "due-diligence checklist", "due diligence checklist", "downloadable summary", "investment summary")),
        ("zoning-feasibility", ("what can i build", "what is permitted", "stories", "maximum height", "setbacks", "parking", "density", "far", "lot coverage", "permitted uses", "multifamily", "zoning standards", "development capacity", "overlay", "redevelopment plan")),
        ("approval-roadmap", ("approval", "permit", "site plan", "variance", "historic review", "application process", "need to file")),
        ("development-scenario-analysis", ("options", "scenarios", "conservative", "by-right", "upside", "change assumptions", "unit mix", "what if", "compare development")),
    )
    _negative = ("hello", "weather", "python function", "zoning means generally", "what is zoning generally")

    def route(self, question: str, *, has_property_context: bool = False) -> SkillRoute:
        text = " ".join(question.casefold().split())
        if not text or any(item in text for item in self._negative):
            return SkillRoute(routing_basis="No property-specific NUIC workflow intent was identified.", confidence="high")
        for skill, terms in self._routes:
            matches = [term for term in terms if term in text]
            if matches:
                return SkillRoute(selected_skill=skill, routing_basis=f"Matched existing deterministic topic vocabulary: {', '.join(matches[:3])}.", confidence="high")
        return SkillRoute(routing_basis="Question did not match a property-specific runtime Skill.", confidence="medium")
