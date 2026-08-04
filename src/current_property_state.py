"""Single Streamlit-session adapter for the current property."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, MutableMapping

from src.schemas.current_property import CurrentPropertyState


CURRENT_PROPERTY_STATE_KEY = "current_property_state"


def build_current_property_state(address: str, result: dict[str, Any]) -> CurrentPropertyState:
    base = deepcopy(result.get("base_zoning") or {})
    plan = deepcopy(result.get("redevelopment_plan") or {})
    overlays = list(result.get("overlays") or result.get("applicable_overlays") or [])
    historic = result.get("historic_district", result.get("historic_context"))
    location = deepcopy(result.get("location") or {})
    documents = deepcopy(result.get("applicable_documents") or [])
    analysis = deepcopy(result.get("development_analysis"))
    lookup_ready = bool(
        location.get("matched_address") or location.get("input_address")
    ) and bool(base.get("zone") or plan.get("plan") or overlays or historic)
    rules_ready = bool(documents or (analysis or {}).get("sources") or result.get("verified_rules"))
    feasibility_ready = bool(
        analysis
        and ((analysis.get("development_options") or analysis.get("development_scenarios")))
    )
    return CurrentPropertyState(
        normalized_address=location.get("matched_address") or address,
        property_record=location,
        parcel_context=deepcopy(result.get("parcel") or result.get("parcel_context") or {}),
        property_context=deepcopy(result),
        zoning_context=deepcopy(result),
        raw_resolved_zoning_context=deepcopy(result),
        base_zoning=base,
        redevelopment_plan=plan,
        applicable_overlays=overlays,
        historic_context=historic,
        applicable_documents=documents,
        development_analysis=analysis,
        unresolved_checks=list(result.get("warnings") or result.get("unresolved_checks") or []),
        lookup_ready=lookup_ready,
        rules_ready=rules_ready,
        feasibility_ready=feasibility_ready,
    )


def store_current_property_state(session: MutableMapping[str, Any], state: CurrentPropertyState) -> None:
    session[CURRENT_PROPERTY_STATE_KEY] = state.model_dump(mode="json")
    # Compatibility mirrors are write-only projections from the canonical state.
    session["zoning_result"] = deepcopy(state.zoning_context)
    if state.development_analysis is not None:
        session["development_analysis"] = deepcopy(state.development_analysis)


def load_current_property_state(session: MutableMapping[str, Any]) -> CurrentPropertyState | None:
    payload = session.get(CURRENT_PROPERTY_STATE_KEY)
    return CurrentPropertyState.model_validate(payload) if payload else None


def attach_development_analysis(session: MutableMapping[str, Any], analysis: dict[str, Any]) -> CurrentPropertyState:
    state = load_current_property_state(session)
    if state is None:
        raise ValueError("CURRENT_PROPERTY_STATE_NOT_READY")
    updated = state.model_copy(update={
        "development_analysis": deepcopy(analysis),
        "rules_ready": bool(analysis.get("sources") or analysis.get("development_standards")),
        "feasibility_ready": bool(analysis.get("development_options") or analysis.get("development_scenarios")),
    })
    store_current_property_state(session, updated)
    return updated


def conversation_projection(state: CurrentPropertyState) -> dict[str, Any]:
    analysis = deepcopy(state.development_analysis or {})
    projection = {
        "normalized_address": state.normalized_address,
        "property_context": deepcopy(state.property_context),
        "zoning_context": deepcopy(state.zoning_context),
        "base_zoning": deepcopy(state.base_zoning),
        "redevelopment_plan": deepcopy(state.redevelopment_plan),
        "applicable_overlays": list(state.applicable_overlays),
        "historic_status": deepcopy(state.historic_context),
        "applicable_documents": deepcopy(state.applicable_documents),
        "verified_rules": deepcopy(
            state.raw_resolved_zoning_context.get("verified_rules") or {}
        ),
        "development_standards": deepcopy(analysis.get("development_standards") or []),
        "development_options": deepcopy(analysis.get("development_options") or {}),
        "development_scenarios": deepcopy(analysis.get("development_scenarios") or {}),
        "approval_paths": deepcopy(
            analysis.get("approval_paths") or analysis.get("approval_path") or {}
        ),
        "financial_results": deepcopy(
            analysis.get("financial_results") or analysis.get("financial_feasibility") or {}
        ),
        "sources": deepcopy(analysis.get("sources") or []),
    }
    return projection
