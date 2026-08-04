"""Single Streamlit-session adapter for the current property."""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from typing import Any, MutableMapping

from src.schemas.current_property import CurrentPropertyState, PropertyQuestionContext


class PropertyStateSynchronizationError(RuntimeError):
    pass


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
    extracted_rules = deepcopy(
        result.get("extracted_rules") or result.get("verified_rules") or {}
    )
    if not extracted_rules and analysis:
        extracted_rules = {
            item.get("category", f"rule_{index}"): deepcopy(item)
            for index, item in enumerate(analysis.get("development_standards") or [])
            if item.get("source_ids") or item.get("sources")
        }
    scenarios = deepcopy(
        (analysis or {}).get("development_scenarios")
        or (analysis or {}).get("development_options")
        or result.get("development_scenarios")
        or {}
    )
    # A completed analysis option is itself downstream evidence that the
    # orchestrator had source-backed rule inputs, even for older serialized
    # analyses that predate the extracted_rules field.
    legacy_supported_analysis = bool(
        analysis and analysis.get("sources") and scenarios
    )
    rules_ready = bool(documents and (extracted_rules or legacy_supported_analysis))
    feasibility_ready = bool(
        scenarios and (
            (_has_calculable_rule(extracted_rules) and _has_scenario_parcel_facts(
                result.get("parcel") or result.get("parcel_context") or {}
            )) or legacy_supported_analysis
        )
    )
    normalized_address = location.get("matched_address") or address
    parcel = deepcopy(result.get("parcel") or result.get("parcel_context") or {})
    fingerprint = property_fingerprint(normalized_address, location, parcel, result)
    return CurrentPropertyState(
        normalized_address=normalized_address,
        property_record=location,
        parcel_context=parcel,
        property_context=deepcopy(result),
        raw_zoning_context=deepcopy(result),
        base_zoning=base,
        redevelopment_plan=plan,
        applicable_overlays=overlays,
        historic_context=historic,
        applicable_documents=documents,
        extracted_rules=extracted_rules,
        development_analysis=analysis,
        development_scenarios=scenarios,
        unresolved_checks=list(result.get("warnings") or result.get("unresolved_checks") or []),
        missing_rule_inputs=[] if rules_ready else ["source-supported core zoning rules"],
        missing_feasibility_inputs=[] if feasibility_ready else _missing_feasibility_inputs(
            result.get("parcel") or result.get("parcel_context") or {}, extracted_rules, scenarios
        ),
        lookup_ready=lookup_ready,
        rules_ready=rules_ready,
        feasibility_ready=feasibility_ready,
        property_fingerprint=fingerprint,
        development_analysis_fingerprint=fingerprint if analysis else None,
        development_options_fingerprint=fingerprint if scenarios else None,
        current_scenario_fingerprint=fingerprint if scenarios else None,
        scenario_input_hash=(analysis or {}).get("development_options", {}).get("scenario_input_hash") if scenarios else None,
        planning_assumptions_fingerprint=fingerprint if analysis and analysis.get("planning_assumptions") else None,
        calculations_fingerprint=fingerprint if analysis and analysis.get("calculations") else None,
        conversation_context_fingerprint=fingerprint,
    )


def store_current_property_state(session: MutableMapping[str, Any], state: CurrentPropertyState) -> None:
    session[CURRENT_PROPERTY_STATE_KEY] = state.model_dump(mode="json")
    # Compatibility mirrors are write-only projections from the canonical state.
    session["zoning_result"] = deepcopy(state.zoning_context)
    if state.development_analysis is not None:
        session["development_analysis"] = deepcopy(state.development_analysis)


def load_current_property_state(session: MutableMapping[str, Any]) -> CurrentPropertyState | None:
    payload = session.get(CURRENT_PROPERTY_STATE_KEY)
    state = CurrentPropertyState.model_validate(payload) if payload else None
    if state and state.property_fingerprint:
        invalid_analysis = bool(
            state.development_analysis
            and state.development_analysis_fingerprint != state.property_fingerprint
        )
        invalid_scenarios = bool(
            state.development_scenarios
            and state.current_scenario_fingerprint != state.property_fingerprint
        )
        if invalid_analysis or invalid_scenarios:
            state = state.model_copy(update={
                "development_analysis": None if invalid_analysis else state.development_analysis,
                "development_scenarios": {},
                "feasibility_ready": False,
                "missing_feasibility_inputs": ["scenarios recalculated for the current property"],
                "development_analysis_fingerprint": None if invalid_analysis else state.development_analysis_fingerprint,
                "development_options_fingerprint": None,
                "current_scenario_fingerprint": None,
                "planning_assumptions_fingerprint": None,
                "calculations_fingerprint": None,
            })
            store_current_property_state(session, state)
    return state


def attach_development_analysis(session: MutableMapping[str, Any], analysis: dict[str, Any]) -> CurrentPropertyState:
    state = load_current_property_state(session)
    if state is None:
        raise ValueError("CURRENT_PROPERTY_STATE_NOT_READY")
    analysis = _refresh_development_options(deepcopy(analysis))
    extracted_rules = {
        item.get("category", f"rule_{index}"): deepcopy(item)
        for index, item in enumerate(analysis.get("development_standards") or [])
        if item.get("source_ids") or item.get("sources")
    }
    extracted_rules.update(deepcopy(analysis.get("verified_rules") or analysis.get("extracted_rules") or {}))
    documents = deepcopy(state.applicable_documents)
    if not documents:
        documents = [
            {"document_id": item["document_id"]}
            for item in analysis.get("sources") or [] if item.get("document_id")
        ]
    scenarios = deepcopy(analysis.get("development_scenarios") or analysis.get("development_options") or {})
    legacy_supported_analysis = bool(analysis.get("sources") and scenarios)
    rules_ready = bool(documents and (extracted_rules or legacy_supported_analysis))
    feasibility_ready = bool(scenarios and ((_has_calculable_rule(extracted_rules) and _has_scenario_parcel_facts(state.parcel_context)) or legacy_supported_analysis))
    updated = state.model_copy(update={
        "development_analysis": deepcopy(analysis),
        "applicable_documents": documents,
        "extracted_rules": extracted_rules,
        "development_scenarios": scenarios,
        "rules_ready": rules_ready,
        "feasibility_ready": feasibility_ready,
        "missing_rule_inputs": [] if rules_ready else ["source-supported core zoning rules"],
        "missing_feasibility_inputs": [] if feasibility_ready else _missing_feasibility_inputs(state.parcel_context, extracted_rules, scenarios),
        "development_analysis_fingerprint": state.property_fingerprint,
        "development_options_fingerprint": state.property_fingerprint if scenarios else None,
        "current_scenario_fingerprint": state.property_fingerprint if scenarios else None,
        "scenario_input_hash": (analysis.get("development_options") or {}).get("scenario_input_hash") if scenarios else None,
        "planning_assumptions_fingerprint": state.property_fingerprint if analysis.get("planning_assumptions") else None,
        "calculations_fingerprint": state.property_fingerprint if analysis.get("calculations") else None,
    })
    store_current_property_state(session, updated)
    return updated


def conversation_projection(state: CurrentPropertyState) -> dict[str, Any]:
    analysis = _refresh_development_options(deepcopy(state.development_analysis or {}))
    projection = {
        "property_fingerprint": state.property_fingerprint,
        "normalized_address": state.normalized_address,
        "property_context": deepcopy(state.property_context),
        "zoning_context": deepcopy(state.zoning_context),
        "base_zoning": deepcopy(state.base_zoning),
        "redevelopment_plan": deepcopy(state.redevelopment_plan),
        "applicable_overlays": list(state.applicable_overlays),
        "historic_status": deepcopy(state.historic_context),
        "applicable_documents": deepcopy(state.applicable_documents),
        "verified_rules": deepcopy(
            state.extracted_rules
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


def _refresh_development_options(analysis: dict[str, Any]) -> dict[str, Any]:
    """Recalculate compatibility options whenever canonical scenario inputs exist."""
    if not analysis.get("scenario_inputs"):
        return analysis
    from src.services.development_options_service import build_development_options_from_analysis

    analysis["development_options"] = build_development_options_from_analysis(
        analysis
    ).model_dump(mode="json")
    return analysis


def build_property_question_context(state: CurrentPropertyState) -> PropertyQuestionContext:
    """Build the only Ask context and enforce the UI/QA zoning invariant."""
    base = state.base_zoning
    if hasattr(base, "model_dump"):
        base = base.model_dump(mode="json")
    elif not isinstance(base, dict) and hasattr(base, "__dataclass_fields__"):
        from dataclasses import asdict
        base = asdict(base)
    base = base if isinstance(base, dict) else {}
    context = PropertyQuestionContext(
        base_zone=base.get("zone"),
        base_zone_name=base.get("name"),
        redevelopment_plan=deepcopy(state.redevelopment_plan),
        overlays=deepcopy(state.applicable_overlays),
        historic_context=deepcopy(state.historic_context),
        applicable_documents=deepcopy(state.applicable_documents),
        extracted_rules=deepcopy(state.extracted_rules),
        parcel_context=deepcopy(state.parcel_context),
        development_analysis=deepcopy(state.development_analysis),
        development_scenarios=deepcopy(state.development_scenarios),
        calculations=deepcopy((state.development_analysis or {}).get("calculations") or {}),
        supporting_sources=deepcopy((state.development_analysis or {}).get("sources") or []),
        unresolved_checks=list(state.unresolved_checks),
        lookup_ready=state.lookup_ready,
        rules_ready=state.rules_ready,
        feasibility_ready=state.feasibility_ready,
        normalized_address=state.normalized_address,
        raw_zoning_context=deepcopy(state.raw_zoning_context),
    )
    qa_base = context.base_zone
    visible_base = (state.base_zoning or {}).get("zone")
    if qa_base != visible_base:
        raise PropertyStateSynchronizationError("Internal property-state synchronization error")
    return context


def property_fingerprint(address, property_record, parcel_context, zoning_context) -> str:
    zoning = {
        "base_zoning": zoning_context.get("base_zoning"),
        "redevelopment_plan": zoning_context.get("redevelopment_plan"),
        "overlays": zoning_context.get("overlays") or zoning_context.get("applicable_overlays"),
        "historic": zoning_context.get("historic_district") or zoning_context.get("historic_context"),
    }
    payload = {
        "normalized_address": str(address).strip().casefold(),
        "block": parcel_context.get("block") or property_record.get("block"),
        "lot": parcel_context.get("lot") or property_record.get("lot"),
        "property_record_id": property_record.get("property_id") or property_record.get("id"),
        "zoning": zoning,
    }
    return sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def ensure_rules_ready(
    session: MutableMapping[str, Any], *, question: str = "How many stories are allowed?"
) -> CurrentPropertyState:
    """Advance a lookup snapshot through local-index rule extraction."""
    state = load_current_property_state(session)
    if state is None:
        raise ValueError("CURRENT_PROPERTY_STATE_NOT_READY")
    if state.rules_ready:
        return state
    unresolved = list(state.unresolved_checks)
    try:
        from src.property_qa import answer_property_question, property_context_from_demo_result
        from src.schemas.in_memory_documents import DocumentAcquisitionMode
        from src.document_resolver import resolve_applicable_documents
        from src.runtime_context import get_runtime_context

        runtime = get_runtime_context()
        if not runtime.hydrated:
            raise RuntimeError("active regulatory index is not hydrated")
        context = build_property_question_context(state).as_demo_result()
        property_record, zoning_record = property_context_from_demo_result(
            context, address=state.normalized_address
        )
        resolution = resolve_applicable_documents(
            property_record=property_record, zoning_record=zoning_record
        )
        documents = [item.model_dump(mode="json") for item in resolution.applicable_documents]
        response = answer_property_question(
            address=state.normalized_address,
            question=question,
            property_record=property_record,
            zoning_record=zoning_record,
            acquisition_mode=DocumentAcquisitionMode.LOCAL_INDEX,
        )
        rules = {
            f"claim_{index}": item.model_dump(mode="json")
            for index, item in enumerate(response.answer_claims)
            if item.source_indexes
        }
        unresolved.extend(response.audit_metadata.blocking_diagnostics)
        ready = bool(documents and rules and runtime.hydrated)
        state = state.model_copy(update={
            "applicable_documents": documents,
            "extracted_rules": rules,
            "rules_ready": ready,
            "missing_rule_inputs": [] if ready else ["source-supported core zoning rules"],
            "unresolved_checks": list(dict.fromkeys(unresolved)),
        })
    except Exception as exc:
        unresolved.append(f"rule_extraction:{type(exc).__name__}: {exc}")
        state = state.model_copy(update={
            "rules_ready": False,
            "missing_rule_inputs": ["source-supported core zoning rules"],
            "unresolved_checks": list(dict.fromkeys(unresolved)),
        })
    store_current_property_state(session, state)
    return state


def ensure_feasibility_ready(session: MutableMapping[str, Any]) -> CurrentPropertyState:
    """Report feasibility gaps without discarding valid lookup/rule state."""
    state = ensure_rules_ready(session)
    ready = bool(
        state.rules_ready
        and state.development_scenarios
        and _has_calculable_rule(state.extracted_rules)
        and _has_scenario_parcel_facts(state.parcel_context)
    )
    state = state.model_copy(update={
        "feasibility_ready": ready,
        "missing_feasibility_inputs": [] if ready else _missing_feasibility_inputs(
            state.parcel_context, state.extracted_rules, state.development_scenarios
        ),
    })
    store_current_property_state(session, state)
    return state


def _has_calculable_rule(rules: dict[str, Any]) -> bool:
    dimensional = ("height", "stories", "coverage", "setback", "density", "far")
    return any(any(token in key.casefold() for token in dimensional) for key in rules)


def _has_scenario_parcel_facts(parcel: dict[str, Any]) -> bool:
    return bool(parcel.get("lot_area_sqft") or parcel.get("area_sqft") or parcel.get("parcel_geometry"))


def _missing_feasibility_inputs(parcel, rules, scenarios) -> list[str]:
    missing = []
    if not _has_calculable_rule(rules):
        missing.append("calculable dimensional rules")
    if not _has_scenario_parcel_facts(parcel):
        missing.append("parcel area or geometry")
    if not scenarios:
        missing.append("generated development scenarios")
    return missing
