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
PROPERTY_REFRESH_NOTICE_KEY = "property_analysis_refresh_notice"
CURRENT_PROPERTY_STATE_SCHEMA_VERSION = 2
CALCULATION_INPUT_VERSION = 2
DEVELOPMENT_OPTIONS_VERSION = 2
VERIFIED_FACTS_VERSION = 2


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
    state = CurrentPropertyState(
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
    return refresh_property_derived_outputs(state) if (analysis or {}).get("scenario_inputs") else state


def store_current_property_state(session: MutableMapping[str, Any], state: CurrentPropertyState) -> None:
    session[CURRENT_PROPERTY_STATE_KEY] = state.model_dump(mode="json")
    # Compatibility mirrors are write-only projections from the canonical state.
    session["zoning_result"] = deepcopy(state.zoning_context)
    if state.development_analysis is not None:
        session["development_analysis"] = deepcopy(state.development_analysis)


def load_current_property_state(session: MutableMapping[str, Any]) -> CurrentPropertyState | None:
    payload = session.get(CURRENT_PROPERTY_STATE_KEY)
    state = CurrentPropertyState.model_validate(payload) if payload else None
    if state and _requires_model_refresh(state):
        refreshed = refresh_property_derived_outputs(state)
        if refreshed.development_analysis is None or not refreshed.verified_property_facts:
            session[PROPERTY_REFRESH_NOTICE_KEY] = "reanalyze"
        else:
            session[PROPERTY_REFRESH_NOTICE_KEY] = "refreshed"
        state = refreshed
        store_current_property_state(session, state)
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
    updated = refresh_property_derived_outputs(updated)
    store_current_property_state(session, updated)
    return updated


def conversation_projection(state: CurrentPropertyState) -> dict[str, Any]:
    state = refresh_property_derived_outputs(state)
    analysis = deepcopy(state.development_analysis or {})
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
        "verified_property_facts": deepcopy(state.verified_property_facts),
        "calculation_input_hash": state.calculation_input_hash,
        "development_options_input_hash": state.development_options_input_hash,
        "verified_facts_input_hash": state.verified_facts_input_hash,
    }
    return projection


def refresh_property_derived_outputs(
    state: CurrentPropertyState, runtime_context: Any = None,
) -> CurrentPropertyState:
    """Upgrade all derived property outputs from one canonical input snapshot."""
    del runtime_context  # Reserved for an explicit calculator runtime, never remote I/O.
    analysis = deepcopy(state.development_analysis or {})
    scenario_inputs = analysis.get("scenario_inputs")
    if not scenario_inputs:
        return state.model_copy(update={
            "development_analysis": None,
            "development_scenarios": {},
            "verified_property_facts": [],
            "feasibility_ready": False,
            "missing_feasibility_inputs": ["Re-run Analyze Property with the current calculation model"],
            "development_analysis_fingerprint": None,
            "development_options_fingerprint": None,
            "current_scenario_fingerprint": None,
            "scenario_input_hash": None,
            "calculation_input_hash": None,
            "development_options_input_hash": None,
            "verified_facts_input_hash": None,
            "state_schema_version": CURRENT_PROPERTY_STATE_SCHEMA_VERSION,
            "calculation_input_version": CALCULATION_INPUT_VERSION,
            "development_options_version": DEVELOPMENT_OPTIONS_VERSION,
            "verified_facts_version": VERIFIED_FACTS_VERSION,
        })
    analysis_address = str(
        (analysis.get("property_summary") or {}).get("normalized_address")
        or state.normalized_address
    )
    if " ".join(analysis_address.casefold().replace(",", " ").split()) != " ".join(
        state.normalized_address.casefold().replace(",", " ").split()
    ):
        return state.model_copy(update={
            "development_analysis": None,
            "development_scenarios": {},
            "verified_property_facts": [],
            "feasibility_ready": False,
            "missing_feasibility_inputs": ["Re-run Analyze Property for the current address"],
            "development_analysis_fingerprint": None,
            "development_options_fingerprint": None,
            "current_scenario_fingerprint": None,
            "calculation_input_hash": None,
            "development_options_input_hash": None,
            "verified_facts_input_hash": None,
            "state_schema_version": CURRENT_PROPERTY_STATE_SCHEMA_VERSION,
            "calculation_input_version": CALCULATION_INPUT_VERSION,
            "development_options_version": DEVELOPMENT_OPTIONS_VERSION,
            "verified_facts_version": VERIFIED_FACTS_VERSION,
        })

    selected_scenario = ((analysis.get("development_options") or {}).get("selected_option_id") or "maximum_by_right")
    calculation_hash = _calculation_input_hash(state, analysis)
    analysis = _refresh_development_options(analysis)
    options = analysis.get("development_options") or {}
    options_hash = _stable_hash({
        "calculation_input_hash": calculation_hash,
        "selected_scenario": options.get("selected_option_id") or selected_scenario,
        "development_options_version": DEVELOPMENT_OPTIONS_VERSION,
    })
    provisional = state.model_copy(update={
        "development_analysis": analysis,
        "development_scenarios": deepcopy(options),
        "state_schema_version": CURRENT_PROPERTY_STATE_SCHEMA_VERSION,
        "calculation_input_version": CALCULATION_INPUT_VERSION,
        "development_options_version": DEVELOPMENT_OPTIONS_VERSION,
        "verified_facts_version": VERIFIED_FACTS_VERSION,
        "calculation_input_hash": calculation_hash,
        "development_options_input_hash": options_hash,
        "scenario_input_hash": options.get("scenario_input_hash"),
        "development_analysis_fingerprint": state.property_fingerprint,
        "development_options_fingerprint": state.property_fingerprint,
        "current_scenario_fingerprint": state.property_fingerprint,
        "feasibility_ready": True,
        "missing_feasibility_inputs": [],
    })
    from src.verified_derived_facts import build_verified_derived_property_facts
    facts = build_verified_derived_property_facts(provisional)
    facts_hash = _stable_hash({
        "calculation_input_hash": calculation_hash,
        "development_options_input_hash": options_hash,
        "facts": facts,
        "verified_facts_version": VERIFIED_FACTS_VERSION,
    })
    return provisional.model_copy(update={
        "verified_property_facts": facts,
        "verified_facts_input_hash": facts_hash,
        "conversation_context_fingerprint": _stable_hash({
            "property_fingerprint": state.property_fingerprint,
            "calculation_input_hash": calculation_hash,
            "development_options_input_hash": options_hash,
            "verified_facts_input_hash": facts_hash,
        }),
    })


def _requires_model_refresh(state: CurrentPropertyState) -> bool:
    version_or_output_stale = any((
        state.state_schema_version != CURRENT_PROPERTY_STATE_SCHEMA_VERSION,
        state.calculation_input_version != CALCULATION_INPUT_VERSION,
        state.development_options_version != DEVELOPMENT_OPTIONS_VERSION,
        state.verified_facts_version != VERIFIED_FACTS_VERSION,
        not state.calculation_input_hash,
        not state.development_options_input_hash,
        not state.verified_facts_input_hash,
    ))
    if version_or_output_stale:
        return True
    analysis = state.development_analysis or {}
    return bool(
        analysis.get("scenario_inputs")
        and _calculation_input_hash(state, analysis) != state.calculation_input_hash
    )


def _calculation_input_hash(state: CurrentPropertyState, analysis: dict[str, Any]) -> str:
    scenario_inputs = analysis.get("scenario_inputs") or {}
    selected_scenario = ((analysis.get("development_options") or {}).get("selected_option_id") or "maximum_by_right")
    return _stable_hash({
        "normalized_address": state.normalized_address,
        "parcel_facts": scenario_inputs.get("parcel"),
        "applicable_documents": sorted(
            str(item.get("document_id") or item.get("id") or "")
            for item in state.applicable_documents
        ),
        "validated_regulatory_assertions": scenario_inputs.get("rules"),
        "planning_assumptions": scenario_inputs.get("assumptions"),
        "selected_scenario": selected_scenario,
        "calculator_version": CALCULATION_INPUT_VERSION,
    })


def _stable_hash(payload: Any) -> str:
    return sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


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
