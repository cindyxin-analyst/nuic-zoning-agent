from __future__ import annotations
from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

from src.conversation.history import append_version, compare_scenario_versions, make_version
from src.conversation.intent import classify_follow_up_intent
from src.conversation.patches import apply_assumption_patch
from src.conversation.recalculation import recalculate_property_scenarios
from src.conversation.repository import DEFAULT_CONVERSATION_REPOSITORY
from src.schemas.conversation import (
    CalculationExplanation, DevelopmentAssumptions, PropertyConversationState,
    PropertyFollowUpResponse, PropertyOptionSummary, PropertySolutionAnswer,
)
from src.settings import get_settings


def create_property_conversation(*, address, property_context, zoning_context, verified_rules, assumptions, scenarios=None, environmental_constraints=None, planning_precedents=None, applicable_document_ids=None, development_analysis=None, session_id=None, repository=DEFAULT_CONVERSATION_REPOSITORY):
    conversation_id, analysis_id = uuid4().hex, uuid4().hex
    session_id = session_id or uuid4().hex
    state = PropertyConversationState(
        conversation_id=conversation_id, session_id=session_id, analysis_id=analysis_id,
        current_address=address, property_context=property_context or {},
        zoning_context=zoning_context or {}, applicable_document_ids=applicable_document_ids or [],
        verified_rules=verified_rules or {}, environmental_constraints=environmental_constraints,
        planning_precedents=planning_precedents or [], current_assumptions=assumptions,
        baseline_assumptions=assumptions.model_copy(deep=True),
        current_scenarios=scenarios or {}, baseline_scenarios=deepcopy(scenarios or {}),
        baseline_development_analysis=deepcopy(development_analysis or {}),
        current_development_analysis=deepcopy(development_analysis or {}),
        current_version_id="pending", baseline_version_id="pending",
    )
    baseline = make_version(state, assumptions=assumptions, parent_version_id=None, changed_fields=[], summary="Baseline assumptions", created_by="system")
    state.scenario_versions=[baseline]; state.current_version_id=baseline.version_id; state.baseline_version_id=baseline.version_id
    repository.save(state)
    return state


def _find_version(state, *, version_id=None, version_number=None):
    for item in state.scenario_versions:
        if (version_id and item.version_id == version_id) or (version_number and item.version_number == version_number): return item
    raise KeyError("VERSION_NOT_FOUND")


def restore_scenario_version(state, version_id, *, source_message_id=None):
    target = _find_version(state, version_id=version_id)
    restored = deepcopy(state)
    restored.current_assumptions=target.assumptions.model_copy(update={"version": state.current_assumptions.version + 1})
    restored.current_scenarios=deepcopy(target.scenario_results); restored.current_financial_results=deepcopy(target.financial_results); restored.current_approval_paths=deepcopy(target.approval_path_results)
    version=make_version(restored, assumptions=restored.current_assumptions, parent_version_id=state.current_version_id, changed_fields=["restore"], summary=f"Restored version {target.version_number}", created_by="user", source_message_id=source_message_id)
    append_version(restored, version); return restored, version


def undo_last_assumption_change(state):
    current=_find_version(state, version_id=state.current_version_id)
    if not current.parent_version_id: return state
    return restore_scenario_version(state, current.parent_version_id)[0]


def reset_to_baseline_assumptions(state):
    return restore_scenario_version(state, state.baseline_version_id)[0]


def explain_calculation(state, calculation_id, version_id=None):
    version = _find_version(state, version_id=version_id) if version_id else _find_version(state, version_id=state.current_version_id)
    registry = state.calculation_registry.get(calculation_id)
    if registry:
        return {"calculation_id": calculation_id, **registry, "assumption_version": version.version_number}
    for result in version.financial_results.values():
        data = result.model_dump() if hasattr(result, "model_dump") else result
        for step in data.get("calculation_steps", []):
            step_data=step.model_dump() if hasattr(step, "model_dump") else step
            if step_data.get("calculation_id") == calculation_id:
                return {**step_data, "assumption_version": version.version_number, "limitations": data.get("warnings", [])}
    if calculation_id == "approval_route":
        return {"formula": "Current procedural rules + scenario triggers + agency dependencies", "inputs": version.approval_path_results, "result": {k: getattr(v, "project_path_type", None) if not isinstance(v, dict) else v.get("project_path_type") for k,v in version.approval_path_results.items()}, "assumption_version": version.version_number, "limitations": ["Preliminary routing requires agency confirmation."]}
    raise KeyError("CALCULATION_NOT_AVAILABLE")


def handle_follow_up(state, message, *, message_id=None):
    intent=classify_follow_up_intent(message)
    if intent.intent_type == "Ambiguous Request":
        return state, PropertyFollowUpResponse(intent=intent, answer="A specific value is required.", clarification_required=intent.ambiguities[0], response_status="Clarification Required")
    if intent.intent_type == "New Property Search":
        return state, PropertyFollowUpResponse(intent=intent, answer="A new property analysis is required before creating a separate conversation state.", response_status="Requires New Property Analysis")
    if intent.intent_type == "Unsupported Change":
        return state, PropertyFollowUpResponse(intent=intent, answer="The requested protected field or safety boundary cannot be changed. A noncompliant concept may only be kept separate as approval-dependent.", warnings=intent.validation_warnings, response_status="Unsupported Change")
    if intent.intent_type in {"Change Assumption","Change Multiple Assumptions"}:
        patch, candidate=apply_assumption_patch(state.current_assumptions, intent.requested_changes, source_message_id=message_id)
        if candidate is None:
            return state, PropertyFollowUpResponse(intent=intent, answer="The requested assumption change was rejected.", assumption_patch=patch, current_version_id=state.current_version_id, warnings=patch.validation_errors, response_status="Unsupported Change" if patch.rejected_changes else "Invalid Assumption")
        updated, plan, diff, version=recalculate_property_scenarios(state, patch)
        return updated, PropertyFollowUpResponse(intent=intent, answer="Assumptions were updated and affected deterministic calculations were recalculated.", assumption_patch=patch, recalculation_plan=plan, recalculation_diff=diff, current_version_id=version.version_id, response_status="Recalculated")
    if intent.intent_type == "Undo Last Change":
        updated=undo_last_assumption_change(state)
        return updated, PropertyFollowUpResponse(intent=intent, answer="The previous valid assumption version was restored as a new version.", current_version_id=updated.current_version_id, response_status="Recalculated")
    if intent.intent_type == "Reset Assumptions":
        updated=reset_to_baseline_assumptions(state)
        return updated, PropertyFollowUpResponse(intent=intent, answer="Baseline assumptions were restored; verified property facts were preserved.", current_version_id=updated.current_version_id, response_status="Recalculated")
    if intent.intent_type == "Restore Version":
        try: target=_find_version(state, version_number=intent.referenced_history_version); updated,_=restore_scenario_version(state,target.version_id)
        except KeyError: return state, PropertyFollowUpResponse(intent=intent, answer="Version not found.", response_status="Failed Closed")
        return updated, PropertyFollowUpResponse(intent=intent, answer=f"Version {intent.referenced_history_version} was restored as a new version.", current_version_id=updated.current_version_id, response_status="Recalculated")
    if intent.requires_comparison:
        current=_find_version(state,version_id=state.current_version_id)
        previous=_find_version(state,version_id=current.parent_version_id) if current.parent_version_id else current
        result=compare_scenario_versions(previous,current)
        return state, PropertyFollowUpResponse(intent=intent,answer="Version comparison completed.",comparison_result=result,current_version_id=state.current_version_id,response_status="Answered")
    if intent.requires_explanation and intent.referenced_calculation_id:
        try: explanation=explain_calculation(state,intent.referenced_calculation_id)
        except KeyError: return state,PropertyFollowUpResponse(intent=intent,answer="The requested calculation is not available.",response_status="Failed Closed")
        return state,PropertyFollowUpResponse(intent=intent,answer=str(explanation),current_version_id=state.current_version_id,response_status="Answered")
    if intent.intent_type == "General Property Follow-up":
        from src.conversation.followup_alignment import (
            ensure_current_development_analysis,
            rebuild_current_development_analysis,
            validate_followup_analysis_consistency,
        )

        current_analysis = ensure_current_development_analysis(state)
        consistency_payload = {
            "property_summary": state.property_context,
            "applicable_zoning": state.zoning_context,
            "scenario_version_id": state.current_version_id,
        }
        if validate_followup_analysis_consistency(current_analysis, consistency_payload):
            if "FOLLOWUP_ANALYSIS_STALE" not in state.warnings:
                state.warnings.append("FOLLOWUP_ANALYSIS_STALE")
            state.current_development_analysis = rebuild_current_development_analysis(state)
        topic = _follow_up_topic(message)
        handler = FOLLOW_UP_HANDLERS.get(topic, handle_general_property_question)
        answer = _append_structured_source_labels(handler(state, message), state)
        return state, PropertyFollowUpResponse(
            intent=intent,
            answer=answer,
            answer_payload=_build_answer_payload(state, topic, answer),
            current_version_id=state.current_version_id,
            supporting_sources=_relevant_supporting_sources(state, message),
            response_status="Answered",
        )
    return state, PropertyFollowUpResponse(intent=intent, answer="The current property state was used; no assumptions or verified facts were changed.", current_version_id=state.current_version_id, response_status="Answered")


def persist_follow_up(repository, state, response, message, message_id):
    if not any(item.get("message_id")==message_id for item in state.chat_history):
        created_at = datetime.now(timezone.utc).isoformat()
        common = {
            "intent_type": response.intent.intent_type,
            "created_at": created_at,
            "version_id": response.current_version_id or state.current_version_id,
            "response_status": response.response_status,
            "warnings": response.warnings,
        }
        state.chat_history.extend([
            {"message_id":message_id, "role":"user", "content":message, **common},
            {"message_id":f"{message_id}:response", "role":"assistant", "content":response.answer, **common},
        ])
    state.chat_history=state.chat_history[-get_settings().max_chat_history_messages:]
    repository.save(state)


def _compose_general_property_answer(state, message):
    """Compose a controlled answer exclusively from the current canonical state."""
    text = message.casefold()
    address = state.current_address
    zone_value = (
        state.zoning_context.get("base_zoning")
        or state.zoning_context.get("zone_code")
        or state.property_context.get("base_zoning")
        or "the currently resolved zoning"
    )
    if isinstance(zone_value, dict):
        zone = " ".join(
            str(zone_value.get(key)) for key in ("zone", "name") if zone_value.get(key)
        ) or "the currently resolved zoning"
    else:
        zone = str(zone_value)
    if "affordable" in text or "aho" in text:
        relevant = {k: v for k, v in state.verified_rules.items() if "afford" in k.casefold() or "aho" in k.casefold()}
        status = f"Current verified AHO facts: {relevant}." if relevant else "AHO applicability is not verified in the current state and requires confirmation."
        return f"For {address}, the current zoning context is {zone}. {status} Applicable documents: {', '.join(state.applicable_document_ids) or 'none verified'}."
    if "planning board" in text or "approval" in text:
        return f"For {address}, the current scenario approval paths are: {_public_value(state.current_approval_paths) or 'not yet determined'}. This is preliminary and any unresolved board trigger requires confirmation."
    if "variance" in text:
        return f"For {address}, a variance cannot be inferred from precedent alone. The current approval paths are {_public_value(state.current_approval_paths) or 'not yet determined'}; by-right compliance, deviations, conditional-use triggers, and missing information must be evaluated separately."
    if "parking" in text:
        parking = {k: v for k, v in state.calculation_registry.items() if "parking" in k.casefold()}
        return f"For {address}, the saved parking calculation is {_public_value(parking) or 'not available'}. A numeric requirement is not stated unless the verified rule, unit/use inputs, exemption status, and calculation lineage are complete."
    if "best value" in text or "best option" in text:
        return f"For {address}, the current scenarios available for comparison are {list(state.current_scenarios)}. Financial results are {state.current_financial_results or 'not calculable with current inputs'}; approval risk and unpriced risks must be considered, so this is not an investment guarantee."
    if "more units" in text or "build more" in text:
        return f"For {address}, options must be screened against {zone}, the verified rules, overlays, current scenarios, and approval paths already saved in this conversation. Current scenarios: {list(state.current_scenarios) or 'none calculated'}. Unverified density or overlay benefits are not assumed."
    return f"For {address}, I used the saved property context, {zone}, applicable documents, verified rules, current scenarios, calculations, and approval paths. No property lookup or assumption was changed."


def _follow_up_topic(message):
    text = message.casefold()
    if "how can i build more units" in text: return "development_capacity"
    if "affordable housing overlay" in text or "aho" in text: return "affordable_housing_overlay"
    if "planning board" in text: return "approval_path"
    if "include affordable units" in text: return "affordable_units_scenario"
    if "how much parking" in text or "parking would be required" in text: return "parking_requirement"
    if any(token in text for token in ("base zoning", "current zoning", "zoning district")): return "base_zoning"
    if "redevelopment plan" in text: return "redevelopment_plan"
    if "historic district" in text or "historic status" in text: return "historic_status"
    if "affordable" in text: return "affordable_units_scenario"
    if "overlay" in text: return "overlay_status"
    if "regulatory document" in text or "applicable document" in text: return "applicable_documents"
    if any(token in text for token in ("block and lot", "parcel area", "lot area")): return "parcel_fact"
    if "parking" in text: return "parking"
    if "stor" in text or "height" in text: return "stories_height"
    if "variance" in text or "deviation" in text: return "variance"
    if "best value" in text or "best option" in text: return "best_value"
    if "more units" in text or "build more" in text: return "development_capacity"
    return "general_property"


def handle_affordable_housing_overlay_question(state, question):
    return handle_affordable_housing_question(state, question)


def handle_affordable_units_scenario_question(state, question):
    return handle_affordable_housing_question(state, question)


def handle_approval_path_question(state, question):
    return handle_planning_board_question(state, question)


def handle_parking_requirement_question(state, question):
    return handle_parking_question(state, question)


def _public_source_labels(state):
    analysis = state.current_development_analysis or {}
    labels = []
    for source in analysis.get("sources") or []:
        title = source.get("document") or source.get("source_title")
        if not title:
            continue
        label = str(title)
        if source.get("section"):
            label += f", {source['section']}"
        if label not in labels:
            labels.append(label)
    return labels[:5]


def _build_answer_payload(state, topic, answer):
    from src.schemas.property_answer_payload import (
        FeasibilityAnswerPayload,
        LookupAnswerPayload,
        RulesAnswerPayload,
    )

    sources = _public_source_labels(state)
    if topic in {
        "base_zoning", "redevelopment_plan", "overlay_status", "historic_status",
        "applicable_documents", "parcel_fact",
    }:
        return LookupAnswerPayload(
            conclusion=answer.split("\n\n", 1)[0],
            verified_facts=[answer],
            unresolved_checks=list(state.warnings),
            supporting_sources=sources or ["Jersey City Land Development Ordinance"],
        )
    if topic in {
        "development_capacity", "best_value", "affordable_housing",
        "affordable_housing_overlay", "affordable_units_scenario",
    }:
        options = _option_payloads(
            (state.current_development_analysis or {}).get("development_options")
            or state.current_scenarios
        )
        def describe(name):
            item = options.get(name) or {}
            return str(item.get("title") or name.replace("_", " ").title()) if item else None
        return FeasibilityAnswerPayload(
            current_capacity=answer.splitlines()[0],
            conservative_option=describe("conservative"),
            maximum_by_right_option=describe("maximum_by_right") or describe("by_right"),
            upside_option=describe("upside"),
            recommendation="Use the structured option comparison and confirm approval-dependent assumptions.",
            approval_risks=["Upside capacity is not a formal entitlement."],
            missing_inputs=_financial_missing_inputs(state),
            supporting_sources=sources,
        )
    return RulesAnswerPayload(
        answer=answer,
        applicable_standards=[],
        missing_standards=[] if state.verified_rules else ["source-supported applicable standard"],
        supporting_sources=sources,
    )


def _rule(state, *names):
    for name in names:
        value = state.verified_rules.get(name)
        if value is not None:
            return value
    for key, value in state.verified_rules.items():
        if any(name in key.casefold() for name in names):
            return value
    return None


def _rule_value(value):
    return value.get("value") if isinstance(value, dict) and "value" in value else value


def _approval_text(value):
    if isinstance(value, dict):
        route = (
            value.get("project_path_type")
            or value.get("board_route")
            or next(
                (
                    item.get("project_path_type") or item.get("board_route")
                    for item in value.values()
                    if isinstance(item, dict)
                    and (item.get("project_path_type") or item.get("board_route"))
                ),
                None,
            )
        )
        return (
            f"Current approval route: {route}."
            if route else
            "The approval route requires confirmation from the current scenario inputs."
        )
    return "The approval route requires confirmation from the current scenario inputs."


def _option_approval_text(options):
    preferred = (
        options.get("maximum_by_right")
        or options.get("by_right")
        or next(iter(options.values()), {})
    )
    route = (
        preferred.get("approval_path_type")
        or preferred.get("legal_pathway")
        or preferred.get("required_reviews")
    )
    if isinstance(route, list):
        route = ", ".join(str(item) for item in route)
    return (
        f"Current option approval route: {route}."
        if route else
        "The approval route requires confirmation from the current scenario inputs."
    )


def _financial_missing_inputs(state):
    assumptions = state.current_assumptions
    missing = []
    market = assumptions.market_assumptions
    cost = assumptions.cost_assumptions
    if market is None or not market.residential_rent_by_unit_type:
        missing.append("Residential rents")
    if market is None or market.residential_vacancy_rate is None:
        missing.append("Vacancy")
    if market is None or market.operating_expense_ratio is None:
        missing.append("Operating expenses")
    if cost is None or cost.hard_cost_per_gross_sqft is None:
        missing.append("Hard cost")
    if cost is None or cost.soft_cost_rate is None:
        missing.append("Soft cost")
    if cost is None or cost.contingency_rate is None:
        missing.append("Contingency")
    if cost is None or cost.acquisition_cost is None:
        missing.append("Acquisition cost")
    return missing


def _option_payloads(value):
    if not isinstance(value, dict):
        return {}
    preferred = {
        key: item for key, item in value.items()
        if key in {"conservative", "maximum_by_right", "by_right", "upside"}
        and isinstance(item, dict)
    }
    return preferred or {
        key: item for key, item in value.items()
        if isinstance(item, dict) and (
            "unit_range" in item or "option_type" in item or "status" in item
        )
    }


def _render_property_solution(solution):
    lines = [solution.direct_answer]
    if solution.current_property_findings:
        lines.append("Current property finding:")
        lines.extend(f"- {item}" for item in solution.current_property_findings)
    if solution.calculations:
        lines.append("Calculation / basis:")
        lines.extend(
            f"- {item.label}: {item.result}. Basis: {item.basis}"
            for item in solution.calculations
        )
    if solution.options:
        lines.append("Available options:")
        lines.extend(
            f"- {item.option_id} — {item.title}: {item.capacity}; "
            f"approval complexity: {item.approval_complexity}"
            + (f"; {item.planning_value}" if item.planning_value else "")
            for item in solution.options
        )
    if solution.recommendation:
        lines.append(f"Recommended next step: {solution.recommendation}")
    if solution.approval_implications:
        lines.append("Approval / risk:")
        lines.extend(f"- {item}" for item in solution.approval_implications)
    if solution.missing_inputs:
        lines.append("Missing confirmation:")
        lines.extend(f"- {item}" for item in solution.missing_inputs)
    lines.append(
        "Planning estimate disclaimer: capacities and option ranges are preliminary "
        "planning estimates, not formal entitlements or investment guarantees."
    )
    return "\n".join(lines)


def _append_structured_source_labels(answer, state):
    from src.conversation.followup_alignment import ensure_current_development_analysis

    analysis = ensure_current_development_analysis(state)
    labels = []
    for source in analysis.get("sources", []):
        title = source.get("document") or source.get("source_title")
        if not title:
            continue
        label = str(title)
        if source.get("section"):
            label += f", {source['section']}"
        if source.get("page"):
            label += f", page {source['page']}"
        if label not in labels:
            labels.append(label)
    if not labels:
        return answer
    return answer + "\nSupporting Sources:\n" + "\n".join(
        f"- {label}" for label in labels[:5]
    )


def ensure_current_derived_result(state, result_type):
    saved = state.calculation_registry.get(result_type)
    if saved and saved.get("version_id", state.current_version_id) == state.current_version_id:
        return saved
    if result_type == "parking":
        scenario = next(iter(state.current_scenarios.values()), {})
        representative = scenario.get("representative_result") or scenario
        units = representative.get("estimated_units") or (
            (scenario.get("unit_range") or [None, None])[1]
        )
        ratio = state.current_assumptions.parking_spaces_per_unit
        if units is not None and ratio is not None:
            raw = float(units) * float(ratio)
            saved = {
                "result": int(raw) if raw.is_integer() else raw,
                "raw_result": raw, "formula": "units × spaces per unit",
                "inputs": {"units": units, "ratio": str(ratio)},
                "rounding_rule": "No independently verified rounding rule is saved.",
                "source_ids": [],
                "version_id": state.current_version_id,
            }
            state.calculation_registry[result_type] = saved
            return saved
    return None


def handle_stories_height_question(state, question):
    stories = _rule_value(_rule(state, "maximum_stories", "max_stories"))
    height = _rule_value(_rule(state, "maximum_height", "max_height"))
    known = []
    if stories is not None: known.append(f"{stories} stories")
    if height is not None: known.append(f"{height} feet")
    if not known:
        return f"For {state.current_address}, maximum stories and height are not independently verified in the current applicable source set. Confirm the controlling district standard before design."
    return (
        f"For {state.current_address}, the verified maximum is {' and '.join(known)}. "
        "This is the by-right regulatory ceiling only where all tier, lot-area, setback, and stepback conditions are satisfied. "
        "Any scenario exceeding it remains approval-dependent."
    )


def handle_base_zoning_question(state, question):
    base = state.zoning_context.get("base_zoning") or {}
    if isinstance(base, str):
        zone, name = base, None
    else:
        zone = base.get("zone") or state.zoning_context.get("zone_code")
        name = base.get("name")
    district = " ".join(item for item in (str(zone or ""), str(name or "")) if item).strip()
    if not district:
        return "The base zoning district is not resolved in the current verified property state."
    plan = state.zoning_context.get("redevelopment_plan") or {}
    plan_name = plan.get("plan") if isinstance(plan, dict) else plan
    overlays = state.zoning_context.get("applicable_overlays") or state.zoning_context.get("overlays") or []
    historic = state.zoning_context.get("historic_context") or state.zoning_context.get("historic_district")
    context_sentence = (
        "No redevelopment plan was detected. " if not plan_name
        else f"The applicable redevelopment plan is {plan_name}. "
    )
    if not historic and not overlays:
        context_sentence += (
            "No historic district or applicable overlay was matched in the "
            "successfully queried official layers."
        )
    else:
        additions = []
        if historic:
            additions.append(f"historic context: {historic}")
        if overlays:
            additions.append("applicable overlays: " + ", ".join(map(str, overlays)))
        context_sentence += "Additional context includes " + "; ".join(additions) + "."
    section = "§345-41" if str(zone).upper() == "R-1" else "the applicable district provisions"
    return (
        f"The property is in the {district} District.\n\n"
        f"{context_sentence}\n\n"
        f"Supporting source: Jersey City Land Development Ordinance, {section}."
    )


def handle_redevelopment_plan_question(state, question):
    plan = state.zoning_context.get("redevelopment_plan") or {}
    name = plan.get("plan") if isinstance(plan, dict) else plan
    return (
        f"The applicable redevelopment plan for {state.current_address} is {name}."
        if name else
        f"No redevelopment plan was detected for {state.current_address} in the successfully queried official layers."
    )


def handle_overlay_status_question(state, question):
    overlays = state.zoning_context.get("applicable_overlays") or state.zoning_context.get("overlays") or []
    return (
        f"The mapped overlays for {state.current_address} are " + ", ".join(map(str, overlays)) + "."
        if overlays else
        f"No mapped overlay was detected for {state.current_address} in the successfully queried official layers."
    )


def handle_historic_status_question(state, question):
    historic = state.zoning_context.get("historic_context") or state.zoning_context.get("historic_district")
    return (
        f"The resolved historic district for {state.current_address} is {historic}."
        if historic else
        f"No historic district was detected for {state.current_address} in the successfully queried official layers."
    )


def handle_applicable_documents_question(state, question):
    labels = _public_source_labels(state)
    if not labels:
        labels = list(state.applicable_document_ids)
    return (
        f"The applicable regulatory documents for {state.current_address} are " + "; ".join(labels) + "."
        if labels else
        f"No applicable regulatory document is resolved for {state.current_address}."
    )


def handle_parcel_fact_question(state, question):
    parcel = state.property_context.get("parcel") or state.property_context.get("parcel_context") or state.property_context
    text = question.casefold()
    if "area" in text:
        area = parcel.get("lot_area_sqft") or parcel.get("area_sqft")
        return (
            f"The verified parcel area for {state.current_address} is {float(area):,.0f} square feet."
            if area is not None else
            f"The parcel area for {state.current_address} is unresolved in the current property record."
        )
    block, lot = parcel.get("block"), parcel.get("lot")
    return (
        f"{state.current_address} is Block {block}, Lot {lot}."
        if block and lot else
        f"The block and lot for {state.current_address} are unresolved in the current property record."
    )


def handle_development_capacity_question(state, question):
    from src.conversation.followup_alignment import (
        ensure_current_development_analysis,
        format_numeric_range,
    )

    analysis = ensure_current_development_analysis(state)
    options_payload = _option_payloads(
        analysis.get("development_options") or state.current_scenarios
    )
    by_right = options_payload.get("maximum_by_right") or options_payload.get("by_right") or {}
    unit = (
        state.calculation_registry.get("estimated_unit_capacity")
        or state.calculation_registry.get("unit_capacity")
        or {}
    )
    scalar_capacity = unit.get("result")
    capacity = (
        f"Approximately {scalar_capacity} units"
        if scalar_capacity is not None
        else format_numeric_range(
            by_right.get("unit_range"),
            unit="units",
            basis="the current efficient-layout assumptions",
        )
    )
    option_rows = []
    for name, option in options_payload.items():
        scenario_label = {
            "conservative": "Current selected scenario",
            "maximum_by_right": "Maximum by-right scenario",
            "by_right": "Maximum by-right scenario",
            "upside": "Upside / requires-review scenario",
        }.get(name, name.replace("_", " ").title())
        option_rows.append(PropertyOptionSummary(
            option_id=name,
            title=f"{scenario_label}: {option.get('title') or name.replace('_', ' ').title()}",
            capacity=format_numeric_range(
                option.get("unit_range"),
                unit="units",
                basis="that option's current assumptions",
            ),
            approval_complexity=str(
                option.get("approval_risk")
                or option.get("implementation_complexity")
                or option.get("status")
                or "Requires review"
            ),
            planning_value=(
                "Recommended in the current structured analysis"
                if option.get("recommended") else None
            ),
        ))
    standards = analysis.get("canonical_standards") or {}
    findings = []
    if standards.get("max_stories") is not None:
        findings.append(f"Verified height control: {standards['max_stories']} stories.")
    if standards.get("max_height_ft") is not None:
        findings.append(f"Verified height control: approximately {standards['max_height_ft']:g} feet.")
    if not findings:
        findings.append("The current envelope, lot size, density controls, and parking rules govern capacity.")
    aho = [
        item for item in analysis.get("development_standards", [])
        if any(token in str(item.get("category", "")).casefold() for token in ("afford", "aho"))
    ]
    if aho:
        findings.append(
            "Affordable-housing treatment follows the current structured analysis and "
            "does not automatically expand the verified physical envelope."
        )
    recommendation_pair = next(
        (
            (name, item) for name, item in options_payload.items()
            if item.get("recommended")
        ),
        ("maximum_by_right", by_right),
    )
    recommendation_name, recommendation_option = recommendation_pair
    recommendation = (
        recommendation_option.get("recommendation_notes")
        if isinstance(recommendation_option.get("recommendation_notes"), str)
        else "Start with the current maximum-by-right or efficiency-optimized option; "
        "confirm lot assembly, overlay eligibility, parking, and relief triggers before pursuing upside."
    )
    recommendation = (
        f"The current structured recommendation is {recommendation_name}: {recommendation}"
    )
    approval = analysis.get("approval_path") or state.current_approval_paths
    approval_text = (
        _approval_text(approval)
        if approval else _option_approval_text(options_payload)
    )
    solution = PropertySolutionAnswer(
        direct_answer=f"For {state.current_address}, the current planning capacity is {capacity}.",
        current_property_findings=findings,
        calculations=[
            CalculationExplanation(
                label="Current by-right capacity",
                result=capacity,
                basis="Current structured development option and saved scenario version.",
            )
        ],
        options=option_rows,
        recommendation=recommendation,
        approval_implications=[approval_text],
        missing_inputs=_financial_missing_inputs(state),
        status="Answered With Calculation" if scalar_capacity is not None or by_right.get("unit_range") else "Partially Answered",
    )
    return _render_property_solution(solution)


def handle_affordable_housing_question(state, question):
    from src.conversation.followup_alignment import ensure_current_development_analysis

    analysis = ensure_current_development_analysis(state)
    rules = [
        item for item in analysis.get("development_standards", [])
        if any(token in str(item.get("category", "")).casefold() for token in ("afford", "aho"))
    ]
    options = _option_payloads(analysis.get("development_options") or {})
    option_findings = [
        f"{name.replace('_', ' ').title()}: "
        f"{option.get('affordable_housing_result') or option.get('precedent_support_summary') or 'impact requires confirmation'}"
        for name, option in options.items()
        if option.get("affordable_housing_result") or option.get("precedent_support_summary")
    ]
    eligibility = (
        "Potentially Applicable"
        if rules or "affordable" in str(analysis.get("applicable_zoning", {})).casefold()
        else "Not Confirmed"
    )
    findings = [
        f"Current property eligibility: {eligibility}.",
        *[
            str(item.get("finding") or item.get("value") or "Applicable obligation requires confirmation.")
            for item in rules
        ],
        *option_findings,
        "AHO participation does not automatically increase the verified physical envelope.",
        "Applicable documents: "
        + (", ".join(state.applicable_document_ids) or "not currently verified")
        + ".",
    ]
    solution = PropertySolutionAnswer(
        direct_answer=f"For {state.current_address}, AHO eligibility is {eligibility}.",
        current_property_findings=findings,
        recommendation=(
            "Confirm the applicable AHO tier, density method, affordable obligation, "
            "agreement requirements, and board route against the current option; "
            "these items must be confirmed before calculating an AHO unit program."
        ),
        approval_implications=[_approval_text(analysis.get("approval_path") or state.current_approval_paths)],
        missing_inputs=["Applicable AHO tier", "Affordable-unit obligation and agreement confirmation"],
        status="Partially Answered" if eligibility == "Not Confirmed" else "Answered",
    )
    return _render_property_solution(solution)


def handle_planning_board_question(state, question):
    route = _public_value(state.current_approval_paths)
    return (
        f"For {state.current_address}, the current scenario approval route is "
        f"{route or 'not yet determined'}. Planning Board review is required only when the saved route identifies a site-plan, subdivision, conditional-use, AHO, or other Planning Board trigger; unresolved triggers require municipal confirmation."
    )


def handle_variance_question(state, question):
    rows = []
    for name, scenario in state.current_scenarios.items():
        status = scenario.get("status") or scenario.get("approval_risk") or "requires review"
        reason = scenario.get("exceeds_verified_limits") or scenario.get("unresolved_items") or []
        rows.append(f"{name}: {status}; reason: {reason or 'no exceedance recorded'}")
    return (
        f"For {state.current_address}, variance/deviation screening by current scenario: "
        f"{'; '.join(rows) or 'no scenarios are available'}. A variance cannot be inferred from precedent alone. Conditional-use approval is not the same as a variance, and precedent alone does not create by-right status."
    )


def handle_parking_question(state, question):
    from src.conversation.followup_alignment import ensure_current_development_analysis

    analysis = ensure_current_development_analysis(state)
    result = ensure_current_derived_result(state, "parking")
    if not result:
        parking_rules = [
            item for item in analysis.get("development_standards", [])
            if "parking" in str(item.get("category", "")).casefold()
        ]
        rule_text = "; ".join(
            str(item.get("finding") or item.get("value")) for item in parking_rules
            if item.get("finding") is not None or item.get("value") is not None
        )
        options = _option_payloads(
            analysis.get("development_options") or state.current_scenarios
        )
        by_right = options.get("maximum_by_right") or options.get("by_right") or {}
        from src.conversation.followup_alignment import format_numeric_range
        parking_range = format_numeric_range(
            by_right.get("parking_range"),
            unit="spaces",
            basis="the current maximum-by-right option",
        )
        return _render_property_solution(PropertySolutionAnswer(
            direct_answer=(
                f"For {state.current_address}, the current parking conclusion is "
                f"{parking_range if parking_range != 'Not currently calculable' else (rule_text or parking_range)}."
            ),
            current_property_findings=[
                "Parking demand, regulatory requirement, and physical parking capacity are separate checks."
            ],
            recommendation="Confirm current use/unit mix, exemptions, bedroom basis, and rounding rule.",
            missing_inputs=["Current unit/use basis", "Parking exemption status", "Verified rounding rule"],
            status="Partially Answered",
        ))
    inputs = result.get("inputs", {})
    return (
        f"For {state.current_address}, the current scenario uses {inputs.get('units')} units. "
        f"Parking formula: {result.get('formula')}; raw calculation: {inputs.get('units')} × "
        f"{inputs.get('ratio')} = {result.get('raw_result')}. Preliminary result: {result.get('result')} spaces. "
        f"Rounding: {result.get('rounding_rule')}. Physical parking capacity and regulatory requirement remain separate checks."
    )


def handle_best_value_question(state, question):
    from src.conversation.followup_alignment import (
        ensure_current_development_analysis,
        format_numeric_range,
    )

    analysis = ensure_current_development_analysis(state)
    options_payload = _option_payloads(
        analysis.get("development_options") or state.current_scenarios
    )
    recommended_name = next(
        (name for name, option in options_payload.items() if option.get("recommended")),
        "maximum_by_right" if "maximum_by_right" in options_payload else (
            "by_right" if "by_right" in options_payload else None
        ),
    )
    options = [
        PropertyOptionSummary(
            option_id=name,
            title=option.get("title") or name.replace("_", " ").title(),
            capacity=format_numeric_range(
                option.get("unit_range"), unit="units",
                basis="the option's current assumptions",
            ),
            approval_complexity=str(
                option.get("approval_risk")
                or option.get("implementation_complexity")
                or option.get("status")
                or "Requires review"
            ),
            planning_value=(
                "Best preliminary planning value"
                if name == recommended_name
                else None
            ),
        )
        for name, option in options_payload.items()
    ]
    financial_missing = _financial_missing_inputs(state)
    recommendation = (
        f"The current structured recommendation is {recommended_name}; use it as the "
        "best preliminary planning-value comparison and confirm the unresolved risks."
        if financial_missing
        else "Compare the current calculated financial results together with approval and unpriced risks."
    )
    return _render_property_solution(PropertySolutionAnswer(
        direct_answer=(
            f"For {state.current_address}, the options can be compared for planning value. "
            + (
                "A best financial value cannot be stated until the missing financial inputs are supplied."
                if financial_missing else
                "Current financial calculations are available but remain preliminary."
            )
        ),
        options=options,
        recommendation=recommendation,
        approval_implications=[
            _approval_text(analysis.get("approval_path") or state.current_approval_paths)
            if (analysis.get("approval_path") or state.current_approval_paths)
            else _option_approval_text(options_payload)
        ],
        missing_inputs=financial_missing,
        status="Partially Answered" if financial_missing else "Answered",
    )
    )


def handle_general_property_question(state, question):
    answer = _compose_general_property_answer(state, question)
    if "I used the saved property context" in answer:
        return (
            f"For {state.current_address}, the requested conclusion cannot be concluded from the "
            "currently verified rules or calculations. The existing property lookup remains "
            "available; confirm the missing municipal standard or project input. "
            "Existing analysis is preserved."
        )
    return answer


FOLLOW_UP_HANDLERS = {
    "base_zoning": handle_base_zoning_question,
    "redevelopment_plan": handle_redevelopment_plan_question,
    "overlay_status": handle_overlay_status_question,
    "historic_status": handle_historic_status_question,
    "applicable_documents": handle_applicable_documents_question,
    "parcel_fact": handle_parcel_fact_question,
    "development_capacity": handle_development_capacity_question,
    "affordable_housing_overlay": handle_affordable_housing_overlay_question,
    "affordable_units_scenario": handle_affordable_units_scenario_question,
    "approval_path": handle_approval_path_question,
    "parking_requirement": handle_parking_requirement_question,
    "affordable_housing": handle_affordable_housing_question,
    "planning_board": handle_planning_board_question,
    "variance": handle_variance_question,
    "parking": handle_parking_question,
    "best_value": handle_best_value_question,
    "stories_height": handle_stories_height_question,
    "general_property": handle_general_property_question,
}


def _public_value(value):
    if isinstance(value, dict):
        return {
            key: _public_value(item)
            for key, item in value.items()
            if key.casefold() not in {
                "internal_path", "local_path", "private_url", "download_url",
                "pdf_download", "source_path",
            }
        }
    if isinstance(value, list):
        return [_public_value(item) for item in value]
    if isinstance(value, str) and (
        value.casefold().startswith(("http://", "https://", "file://"))
        or ":\\" in value
    ):
        return "Reference omitted"
    return value


def _relevant_supporting_sources(state, message):
    from src.schemas.property_rules import SourceCitation

    tokens = set(message.casefold().replace("?", "").split())
    candidates = []
    for key, value in state.verified_rules.items():
        if tokens and not tokens.intersection(key.casefold().replace("_", " ").split()):
            continue
        if not isinstance(value, dict):
            continue
        for citation in value.get("citations", []):
            try:
                candidates.append(SourceCitation.model_validate(citation))
            except (TypeError, ValueError):
                continue
    return candidates[:5]


class PropertyConversationService:
    """Shared Phase 28 entry point used by API and Streamlit adapters."""

    @staticmethod
    def handle_follow_up(state, message, *, message_id=None):
        return handle_follow_up(state, message, message_id=message_id)
