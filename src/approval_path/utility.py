from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any

from src.approval_path.common import text_contains, truthy, value
from src.schemas.approval_path import AgencyReviewRequirement, UtilityReviewResult

JCMUA_WARNING = (
    "Public information identifies the review path. Site-specific water and sewer "
    "capacity is not verified. JCMUA confirmation is required."
)


class UtilityRequirementProvider(ABC):
    @abstractmethod
    def screen(self, property_context: Any, proposed_scenario: Any, environmental_constraints: Any = None) -> UtilityReviewResult: ...


def _req(identifier: str, review: str, trigger: str, *, docs=(), professionals=()) -> AgencyReviewRequirement:
    return AgencyReviewRequirement(
        requirement_id=identifier, agency="Jersey City Municipal Utilities Authority",
        agency_level="municipal utility authority", review_type=review,
        trigger_type="project_characteristic", trigger_description=trigger,
        trigger_status="Detected", requirement_status="Requires Agency Confirmation",
        applicability_status="Potentially Applicable", required_documents=list(docs),
        required_professionals=list(professionals),
        known_submission_steps=["Confirm current JCMUA submission requirements.", "Submit project-specific utility information for agency review."],
        data_quality_notes=["No parcel-specific capacity confirmation was supplied."],
        warnings=[JCMUA_WARNING],
    )


class JCMUARequirementProvider(UtilityRequirementProvider):
    def screen(self, property_context: Any, proposed_scenario: Any, environmental_constraints: Any = None) -> UtilityReviewResult:
        new = truthy(proposed_scenario, "new_construction") or text_contains(proposed_scenario, ("new construction",))
        change = truthy(proposed_scenario, "change_of_use") or text_contains(proposed_scenario, ("change of use",))
        units = value(proposed_scenario, "unit_count", "proposed_units")
        existing = value(property_context, "unit_count", "existing_units")
        increase = bool(units is not None and existing is not None and units > existing) or text_contains(proposed_scenario, ("unit increase", "additional unit"))
        commercial = text_contains(proposed_scenario, ("commercial", "retail", "restaurant", "mixed-use", "mixed use"))
        modified = truthy(proposed_scenario, "utility_connection_modified", "added_plumbing_fixtures") or change or increase
        storm = text_contains(environmental_constraints, ("stormwater", "flood", "waterfront"))
        requirements = []
        if new: requirements.append(_req("jcmua_water_connection", "Water service/connection review", "New construction", docs=("utility site plan", "water demand"), professionals=("professional engineer",)))
        elif modified: requirements.append(_req("jcmua_water_modification", "Water service modification review", "Changed demand or connection", docs=("existing service information", "water demand")))
        if new or increase or change or commercial:
            requirements.append(_req("jcmua_sewer_review", "Sewer connection and capacity confirmation", "New construction, unit increase, commercial use, or change of use", docs=("sewer flow calculation", "fixture count"), professionals=("professional engineer",)))
        if storm:
            requirements.append(_req("jcmua_stormwater_review", "Stormwater management review", "Environmental/stormwater screening trigger", docs=("stormwater concept", "topographic survey"), professionals=("civil engineer",)))
        if new or increase:
            requirements.append(_req("jcmua_twa_screening", "Treatment Works Approval screening", "New or materially increased sanitary flow"))
            requirements.append(_req("jcmua_fire_flow", "Fire service and fire-flow confirmation", "New construction or increased intensity", docs=("fire-flow demand",)))
        status = "Requires Agency Confirmation" if requirements else "Not Verified"
        return UtilityReviewResult(
            water_service_review_status=status if new or modified else "Not Verified",
            water_connection_type="new" if new else ("modified" if modified else None),
            water_service_upgrade_likely=True if new or increase or commercial else None,
            sewer_service_review_status=status,
            new_sewer_connection_likely=True if new else None,
            sewer_connection_modification_likely=True if modified and not new else None,
            sewer_capacity_verified=None,
            stormwater_review_status="Requires Agency Confirmation" if storm else "Not Verified",
            stormwater_management_review_likely=True if storm else None,
            treatment_works_approval_status="Requires Agency Confirmation" if new or increase else "Not Verified",
            treatment_works_approval_likely=True if new or increase else None,
            fire_service_review_status="Requires Agency Confirmation" if new or increase else "Not Verified",
            fire_flow_confirmation_required=True if new or increase else None,
            electric_service_review_status="Requires Provider Confirmation",
            electric_service_upgrade_likely=True if new or increase or commercial else None,
            gas_service_review_status="Requires Provider Confirmation",
            gas_availability_verified=None, utility_requirements=requirements,
            data_quality_notes=["Utility capacity and service availability require parcel-specific provider confirmation."],
            warnings=[JCMUA_WARNING], overall_status=status,
        )


class ElectricServiceRequirementProvider(JCMUARequirementProvider):
    pass


class GasServiceRequirementProvider(JCMUARequirementProvider):
    pass


def get_jcmua_review_requirements(property_context, proposed_scenario, environmental_constraints=None, *, source_available=True):
    result = JCMUARequirementProvider().screen(property_context, proposed_scenario, environmental_constraints)
    if not source_available:
        result.overall_status = "Source Unavailable"
        result.water_service_review_status = "Source Unavailable"
        result.sewer_service_review_status = "Source Unavailable"
        result.data_quality_notes.append("SOURCE_UNAVAILABLE: current public source could not be consulted.")
        for requirement in result.utility_requirements:
            requirement.requirement_status = "Source Unavailable"
        result.sewer_capacity_verified = None
        result.gas_availability_verified = None
    return result


screen_utility_requirements = get_jcmua_review_requirements
