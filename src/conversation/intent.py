from __future__ import annotations
import re
from decimal import Decimal
from src.schemas.conversation import FollowUpIntent


def extract_assumption_changes(message: str) -> tuple[dict, list[str]]:
    text = " ".join(message.casefold().replace(",", "").split())
    changes, ambiguities = {}, []
    patterns = (
        (r"(?:average unit size|average units?|unit size)(?: is| to| of| use)? \$?(\d+(?:\.\d+)?)\s*(?:sq ft|square feet|sqft)", "average_unit_size_sqft"),
        (r"(?:use\s+)?(\d+(?:\.\d+)?)\s*(?:sq ft|square feet|sqft)\s*(?:average units?|average unit size|unit size)", "average_unit_size_sqft"),
        (r"(?:planning efficiency)(?: is| to| of| use)? (\d+(?:\.\d+)?)\s*%", "planning_efficiency"),
        (r"(?:ground-floor retail|ground floor retail|retail)(?: area)?(?: is| to| of| add| use)? \$?(\d+(?:\.\d+)?)\s*(?:sq ft|square feet|sqft)", "ground_floor_retail_sqft"),
        (r"(?:add\s+)?(\d+(?:\.\d+)?)\s*(?:sq ft|square feet|sqft)(?:\s+of)?\s*(?:ground-floor retail|ground floor retail|retail)", "ground_floor_retail_sqft"),
        (r"(?:commercial area)(?: is| to| of| use)? \$?(\d+(?:\.\d+)?)\s*(?:sq ft|square feet|sqft)", "commercial_area_sqft"),
        (r"(?:hard costs?|hard cost per square foot)(?: is| to| of| use)? \$?(\d+(?:\.\d+)?)\s*(?:per square foot|per sq ft|/sf|psf)?", "cost_assumptions.hard_cost_per_gross_sqft"),
        (r"(?:vacancy)(?: is| to| of| increase to| use)? (\d+(?:\.\d+)?)\s*%", "market_assumptions.residential_vacancy_rate"),
        (r"(?:target yield)(?: is| to| of| use)? (\d+(?:\.\d+)?)\s*%", "target_yield"),
        (r"(?:parking)(?: is| to| of| use)? (\d+(?:\.\d+)?)\s*spaces? per unit", "parking_spaces_per_unit"),
        (r"(?:add|use|set)?\s*(?:a\s*)?(\d+(?:\.\d+)?)\s*(?:sq ft|square feet|sqft)\s*courtyard", "courtyard_area_sqft"),
        (r"(?:courtyard width)(?: is| to| of| use)?\s*(\d+(?:\.\d+)?)\s*(?:ft|feet)?", "courtyard_width_ft"),
        (r"(?:building depth)(?: is| to| of| use)?\s*(\d+(?:\.\d+)?)\s*(?:ft|feet)?", "preferred_building_depth_ft"),
        (r"(?:show|use|set)?\s*(?:a\s*)?(\d+)[ -]stor(?:y|ies)", "preferred_story_count"),
    )
    for pattern, field in patterns:
        match = re.search(pattern, text)
        if match:
            value = Decimal(match.group(1))
            changes[field] = value / 100 if field in {"planning_efficiency", "market_assumptions.residential_vacancy_rate", "target_yield"} else value
    if re.search(r"\b(remove|clear)\s+(?:the\s+)?courtyard", text):
        changes["courtyard_area_sqft"] = Decimal(0)
    word_story = re.search(r"\b(one|two|three|four|five|six|seven|eight|nine|ten)[ -]stor(?:y|ies)\b", text)
    if word_story:
        changes["preferred_story_count"] = {
            "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        }[word_story.group(1)]
    one = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:1br|one-bedroom|one bedroom)", text)
    two = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:2br|two-bedroom|two bedroom)", text)
    studio = re.search(r"(\d+(?:\.\d+)?)\s*%\s*studio", text)
    if any((one, two, studio)):
        mix = {}
        if one: mix["one_bedroom"] = Decimal(one.group(1)) / 100
        if two: mix["two_bedroom"] = Decimal(two.group(1)) / 100
        if studio: mix["studio"] = Decimal(studio.group(1)) / 100
        changes["unit_mix_percent"] = mix
    affordable = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(?:of\s+)?(?:the\s+)?units?\s+(?:are\s+)?affordable", text)
    if affordable:
        changes["affordable_unit_pct"] = Decimal(affordable.group(1)) / 100
    rent = re.search(r"\$?(\d+(?:\.\d+)?)\s*(?:rent)?\s*(?:for)?\s*(?:1br|one-bedroom|one bedroom)", text)
    if rent:
        if not any(word in text for word in ("monthly", "per month", "/month", "annual", "per year")):
            ambiguities.append("Specify whether the one-bedroom rent is monthly or annual.")
        else:
            amount = Decimal(rent.group(1))
            if any(word in text for word in ("annual", "per year")): amount /= 12
            changes["market_assumptions.residential_rent_by_unit_type"] = {"one_bedroom": amount}
    return changes, ambiguities


def classify_follow_up_intent(message: str) -> FollowUpIntent:
    text = " ".join(message.casefold().split())
    if any(token in text for token in ("http://", "https://", "raw sql", "internal path", "api key", "disable fail-closed", "disable fail closed", "set rule verified", "mark as verified")):
        return FollowUpIntent(intent_type="Unsupported Change", validation_warnings=["The request attempts to alter a protected safety or source boundary."])
    protected = {
        "maximum height": "max_height_ft", "max height": "max_height_ft",
        "maximum stories": "max_stories", "zoning district": "base_zoning",
        "redevelopment plan": "redevelopment_plan", "lot area": "lot_area_sqft",
    }
    if any(word in text for word in ("change", "set", "use", "ignore")):
        protected_field = next((field for token, field in protected.items() if token in text), None)
        if protected_field:
            return FollowUpIntent(intent_type="Unsupported Change", requested_changes={protected_field: None}, validation_warnings=["The verified zoning standard cannot be changed as a planning assumption. A different concept must remain approval-dependent."])
    if re.search(r"\b(analyze|search|look at)\s+\d+.+(?:street|st|avenue|ave|road|rd)\b|\binstead\b.*\d+", text):
        return FollowUpIntent(intent_type="New Property Search", requires_property_reload=True)
    if re.search(r"\bundo\b", text): return FollowUpIntent(intent_type="Undo Last Change")
    if re.search(r"\breset\b", text): return FollowUpIntent(intent_type="Reset Assumptions")
    restore = re.search(r"\brestore (?:version )?(\d+)\b", text)
    if restore: return FollowUpIntent(intent_type="Restore Version", referenced_history_version=int(restore.group(1)))
    changes, ambiguities = extract_assumption_changes(message)
    if ambiguities:
        return FollowUpIntent(intent_type="Ambiguous Request", requested_changes=changes, ambiguities=ambiguities, confidence="high")
    if changes:
        financial = any(k.startswith(("market_", "cost_")) or k == "target_yield" for k in changes)
        approval = any(k.startswith("building_code") or k in {"ground_floor_retail_sqft", "commercial_area_sqft"} for k in changes)
        return FollowUpIntent(
            intent_type="Change Multiple Assumptions" if len(changes) > 1 else "Change Assumption",
            requested_changes=changes, requires_scenario_recalculation=not financial or approval,
            requires_financial_recalculation=True,
            requires_approval_path_recalculation=approval,
        )
    if "compare" in text:
        return FollowUpIntent(intent_type="Compare With Previous Version" if "previous" in text else "Compare Scenarios", requires_comparison=True)
    if re.search(r"\bhow did you calculate\b|\bexplain\b|\bwhy did\b|\bwhy is\b", text):
        ids = {"noi":"noi", "yield":"yield", "unit":"unit_capacity", "approval":"approval_route", "parking":"parking", "setback":"setback_envelope", "upper floor":"story_envelope", "slope":"slope"}
        calc = next((value for token, value in ids.items() if token in text), None)
        return FollowUpIntent(intent_type="Explain Calculation" if calc else "Explain Rule", requires_explanation=True, referenced_calculation_id=calc)
    if "precedent" in text or "similar case" in text: return FollowUpIntent(intent_type="Ask About Precedent", requires_precedent_search=True)
    if any(x in text for x in ("environmental", "flood", "wetland", "contamination")): return FollowUpIntent(intent_type="Ask About Environmental Constraint", requires_environmental_query=True)
    if "missing" in text: return FollowUpIntent(intent_type="Ask About Missing Information")
    if "assumption" in text: return FollowUpIntent(intent_type="Show Current Assumptions")
    if "verified fact" in text: return FollowUpIntent(intent_type="Show Verified Facts")
    if "history" in text: return FollowUpIntent(intent_type="Show Change History")
    if any(x in text for x in ("more profitable", "better rent", "add more units", "reduce parking", "average costs", "more realistic")):
        return FollowUpIntent(intent_type="Ambiguous Request", ambiguities=["Provide one explicit numeric assumption to change."], confidence="high")
    return FollowUpIntent(intent_type="General Property Follow-up", confidence="low")
