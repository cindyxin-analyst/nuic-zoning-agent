from __future__ import annotations

from collections import Counter
from typing import Any, Literal

from src.schemas.planning_precedent import (
    PrecedentMatch, PrecedentPatternSummary,
)
from src.schemas.development_analysis import DevelopmentAnalysis
from src.schemas.development_options import DevelopmentOptionType


PrecedentRisk = Literal[
    "Lower Precedent Risk", "Moderate Precedent Risk",
    "Higher Precedent Risk", "Insufficient Precedent Data",
]


def derive_precedent_risk(target_scenario: dict[str, Any],
                          precedent_matches: list[PrecedentMatch]) -> PrecedentRisk:
    verified = [item for item in precedent_matches
                if item.precedent_case.final_decision_status.startswith("Verified ")
                and item.similarity_band != "Not Comparable"]
    if len(verified) < 2: return "Insufficient Precedent Data"
    approved = sum("Approved" in item.precedent_case.final_decision_status for item in verified)
    denied = sum(item.precedent_case.final_decision_status == "Verified Denied" for item in verified)
    material = sum(bool(item.material_differences) for item in verified)
    if denied > approved or material > len(verified) / 2: return "Higher Precedent Risk"
    if approved >= 3 and denied == 0 and material == 0: return "Lower Precedent Risk"
    return "Moderate Precedent Risk"


def _common(values: list[str]) -> list[str]:
    counts = Counter(value.strip() for value in values if value.strip())
    return [value for value, count in sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold()))
            if count >= 2 or len(counts) == 1]


def summarize_precedent_patterns(matches: list[PrecedentMatch]) -> PrecedentPatternSummary:
    unique = {item.case_id: item for item in matches
              if item.precedent_case.final_decision_status.startswith("Verified ")
              and not item.precedent_case.superseded}
    cases = [item.precedent_case for item in unique.values()]
    summary = PrecedentPatternSummary(
        common_variances=_common([r.relief_type for c in cases for r in c.requested_variances]),
        common_deviations=_common([r.relief_type for c in cases for r in c.requested_deviations]),
        common_waivers=_common([r.relief_type for c in cases for r in c.requested_waivers]),
        common_approval_conditions=_common([condition.condition_text for c in cases for condition in c.approval_conditions]),
        common_staff_concerns=_common([c.staff_recommendation for c in cases if c.staff_recommendation]),
        verified_comparable_cases=len(cases),
        approved_cases=sum("Approved" in c.final_decision_status for c in cases),
        denied_cases=sum(c.final_decision_status == "Verified Denied" for c in cases),
    )
    if len(cases) < 5: summary.data_limitations.append("Limited sample size.")
    return summary


def precedent_is_not_by_right(match: PrecedentMatch) -> bool:
    return bool(
        match.precedent_case.requested_variances
        or match.precedent_case.requested_deviations
        or match.precedent_case.requested_waivers
    )


def attach_precedents_to_analysis(
    analysis: DevelopmentAnalysis, matches: list[PrecedentMatch],
) -> DevelopmentAnalysis:
    summary = summarize_precedent_patterns(matches)
    risk = derive_precedent_risk({}, matches)
    options = analysis.development_options
    if options:
        updates = {}
        for name in ("conservative", "maximum_by_right", "upside"):
            option = getattr(options, name)
            selected = [
                item for item in matches
                if not (
                    option.option_type is DevelopmentOptionType.MAXIMUM_BY_RIGHT
                    and precedent_is_not_by_right(item)
                )
            ]
            note = (
                "Approval-dependent. Prior approval does not establish entitlement. "
                "Board and professional review required."
                if option.option_type is DevelopmentOptionType.UPSIDE
                else "Planning precedent context only; current verified zoning controls."
            )
            updates[name] = option.model_copy(update={
                "comparable_precedent_case_ids": [item.case_id for item in selected],
                "precedent_risk": derive_precedent_risk({}, selected),
                "precedent_support_summary": note,
                "precedent_material_differences": list(dict.fromkeys(
                    difference for item in selected for difference in item.material_differences
                )),
                "common_approval_conditions": summary.common_approval_conditions,
                "precedent_data_limitations": summary.data_limitations,
            })
        options = options.model_copy(update=updates)
    return analysis.model_copy(update={
        "planning_precedents": matches, "precedent_summary": summary,
        "precedent_risk": risk, "development_options": options,
    })
