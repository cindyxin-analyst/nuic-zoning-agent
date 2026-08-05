from __future__ import annotations
from copy import deepcopy
import logging
from uuid import uuid4

from src.conversation.repository import SessionConversationStateRepository
from src.schemas.conversation import DevelopmentAssumptions

CANONICAL_CONVERSATION_STATE_KEY = "property_conversation_state"
CONVERSATION_ID_KEY = "property_conversation_id"
SESSION_ID_KEY = "property_conversation_session_id"
REPOSITORY_KEY = "property_conversation_repository"
REPOSITORY_STORE_KEY = "property_conversation_repository_store"
PROCESSING_KEY = "property_followup_processing"
ERROR_KEY = "property_followup_error"
ASSUMPTION_PROFILE_STATUS_KEY = "assumption_profile_status"
ASSUMPTION_PROFILE_ERROR_CODE_KEY = "assumption_profile_error_code"
ASSUMPTION_PROFILE_UNAVAILABLE = "ASSUMPTION_PROFILE_UNAVAILABLE"
ASSUMPTION_PROFILE_READY = "ASSUMPTION_PROFILE_READY"
LEGACY_ASSUMPTION_KEY = "development_scenario_assumptions"
DEPRECATION_NOTE = "Legacy scenario keys are read once during migration; canonical conversation state is never overwritten by widgets."


def store_canonical_state(session_state, state):
    session_state[CANONICAL_CONVERSATION_STATE_KEY] = state.model_dump(mode="json")


def load_canonical_state(session_state):
    from src.schemas.conversation import PropertyConversationState
    payload=session_state.get(CANONICAL_CONVERSATION_STATE_KEY)
    return PropertyConversationState.model_validate(payload) if payload else None


def append_chat_message_once(state, *, message_id, role, content):
    if not any(item.get("message_id")==message_id for item in state.chat_history):
        state.chat_history.append({"message_id":message_id,"role":role,"content":content})
    return state


def property_context_changed(state, property_fingerprint):
    from src.conversation.history import fingerprint
    return state is not None and fingerprint(state.property_context) != property_fingerprint


def get_session_repository(session_state):
    if REPOSITORY_STORE_KEY not in session_state:
        session_state[REPOSITORY_STORE_KEY] = {}
    if REPOSITORY_KEY not in session_state:
        session_state[REPOSITORY_KEY] = SessionConversationStateRepository(
            session_state[REPOSITORY_STORE_KEY]
        )
    return session_state[REPOSITORY_KEY]


def _analysis_assumptions(analysis, session_state=None):
    payload = analysis.get("current_assumptions") or analysis.get("planning_assumptions")
    if payload:
        try:
            return DevelopmentAssumptions.model_validate(payload)
        except Exception:
            pass
    from src.conversation.assumption_profiles import (
        AssumptionProfileError,
        load_active_assumption_profile,
        non_null_profile_changes,
    )

    try:
        profile, errors = load_active_assumption_profile()
    except AssumptionProfileError as exc:
        logging.getLogger(__name__).exception(
            "Assumption profile initialization failed [%s]", exc.error_code
        )
        if session_state is not None:
            session_state[ASSUMPTION_PROFILE_STATUS_KEY] = ASSUMPTION_PROFILE_UNAVAILABLE
            session_state[ASSUMPTION_PROFILE_ERROR_CODE_KEY] = exc.error_code
        return DevelopmentAssumptions(
            assumption_set_id=uuid4().hex,
            source_type="System Default",
            source_notes=[
                ASSUMPTION_PROFILE_UNAVAILABLE,
                "Planning assumption defaults are temporarily unavailable.",
                "No financial or planning values have been inferred.",
            ],
        )
    if session_state is not None:
        session_state[ASSUMPTION_PROFILE_STATUS_KEY] = ASSUMPTION_PROFILE_READY
        session_state.pop(ASSUMPTION_PROFILE_ERROR_CODE_KEY, None)
    if profile and not errors:
        payload = {
            "assumption_set_id": profile["assumption_set_id"],
            "version": int(profile["version"]),
            "source_type": "Administrator Planning Assumption",
            "source_notes": [
                f'Loaded validated profile {profile["assumption_set_id"]} version {profile["version"]}.'
            ],
        }
        for path, value in non_null_profile_changes(profile).items():
            current = payload
            parts = path.split(".")
            for part in parts[:-1]:
                current = current.setdefault(part, {})
            current[parts[-1]] = value
        return DevelopmentAssumptions.model_validate(payload)
    notes = ["No completed NUIC planning assumption profile is configured."]
    if errors:
        notes.extend(errors)
    return DevelopmentAssumptions(
        assumption_set_id=uuid4().hex,
        source_type="System Default",
        source_notes=notes,
    )


def apply_panel_assumption_changes(session_state, changes):
    """Use the canonical chat patch/recalculation pipeline for panel edits."""
    from src.conversation.patches import apply_assumption_patch
    from src.conversation.recalculation import recalculate_property_scenarios

    state = load_canonical_state(session_state)
    if state is None:
        raise ValueError("Canonical property conversation state is unavailable.")
    patch, candidate = apply_assumption_patch(
        state.current_assumptions,
        changes,
        source_message_id="planning-assumptions-panel",
    )
    if candidate is None:
        return patch, None, None
    updated, plan, diff, version = recalculate_property_scenarios(state, patch)
    repository = get_session_repository(session_state)
    repository.save(updated)
    store_canonical_state(session_state, updated)
    return patch, diff, version


def apply_admin_assumption_profile(session_state, profile):
    """Apply validated non-null profile values through the canonical patch path."""
    from src.conversation.assumption_profiles import (
        non_null_profile_changes,
        validate_assumption_profile,
    )

    errors = validate_assumption_profile(profile)
    if errors:
        raise ValueError("Invalid assumption profile: " + "; ".join(errors))
    patch, diff, version = apply_panel_assumption_changes(
        session_state, non_null_profile_changes(profile)
    )
    if version is None:
        return patch, diff, version
    state = load_canonical_state(session_state)
    state.current_assumptions = state.current_assumptions.model_copy(update={
        "assumption_set_id": profile["assumption_set_id"],
        "source_type": "Administrator Planning Assumption",
        "source_notes": [
            f'Loaded profile {profile["assumption_set_id"]} version {profile["version"]}.'
        ],
    })
    state.scenario_versions[-1].assumptions = state.current_assumptions
    state.scenario_versions[-1].assumption_set_id = profile["assumption_set_id"]
    repository = get_session_repository(session_state)
    repository.save(state)
    store_canonical_state(session_state, state)
    return patch, diff, state.scenario_versions[-1]


def ensure_property_conversation_state(analysis, session_state):
    """Create the canonical state once after analysis, or reuse it on rerun."""
    from src.conversation.history import fingerprint
    from src.conversation.service import create_property_conversation

    if not analysis:
        return None
    existing = load_canonical_state(session_state)
    property_context = deepcopy(
        analysis.get("property_context")
        or analysis.get("parcel")
        or analysis.get("property_summary")
        or {
            key: analysis.get(key)
            for key in ("normalized_address", "block", "lot", "parcel_geometry")
            if analysis.get(key) is not None
        }
    )
    if analysis.get("property_fingerprint"):
        property_context["property_fingerprint"] = analysis["property_fingerprint"]
    analysis_fingerprint = fingerprint(property_context)
    if existing and not property_context_changed(existing, analysis_fingerprint):
        if not existing.baseline_development_analysis:
            existing.baseline_development_analysis = deepcopy(analysis)
        if not existing.current_development_analysis:
            existing.current_development_analysis = deepcopy(analysis)
        if not existing.verified_rules and analysis.get("development_standards"):
            existing.verified_rules = {
                item.get("category", f"rule_{index}"): deepcopy(item)
                for index, item in enumerate(analysis["development_standards"])
            }
        if not existing.current_scenarios and analysis.get("development_options"):
            existing.current_scenarios = {
                key: deepcopy(analysis["development_options"][key])
                for key in ("conservative", "maximum_by_right", "upside")
                if analysis["development_options"].get(key)
            }
        existing.current_approval_paths = existing.current_approval_paths or deepcopy(
            analysis.get("approval_paths") or analysis.get("approval_path") or {}
        )
        existing.current_financial_results = existing.current_financial_results or deepcopy(
            analysis.get("financial_results") or analysis.get("financial_feasibility") or {}
        )
        existing.environmental_constraints = (
            existing.environmental_constraints
            or deepcopy(analysis.get("environmental_constraints"))
        )
        existing.planning_precedents = (
            existing.planning_precedents
            or deepcopy(analysis.get("planning_precedents") or [])
        )
        existing.precedent_summary = (
            existing.precedent_summary
            or deepcopy(analysis.get("precedent_summary"))
        )
        existing.calculation_registry.update(_baseline_calculation_registry(analysis, existing))
        repository = get_session_repository(session_state)
        repository.save(existing)
        store_canonical_state(session_state, existing)
        session_state[CONVERSATION_ID_KEY] = existing.conversation_id
        session_state[SESSION_ID_KEY] = existing.session_id
        return existing

    repository = get_session_repository(session_state)
    session_id = session_state.get(SESSION_ID_KEY) or uuid4().hex
    address = (
        analysis.get("normalized_address")
        or analysis.get("address")
        or (analysis.get("property_summary") or {}).get("normalized_address")
        or property_context.get("address")
        or "Current property"
    )
    standards = {
        item.get("category", f"rule_{index}"): deepcopy(item)
        for index, item in enumerate(analysis.get("development_standards") or [])
    }
    options = analysis.get("development_options") or {}
    scenarios = deepcopy(analysis.get("current_scenarios") or {})
    if not scenarios and isinstance(options, dict):
        scenarios = {
            key: deepcopy(options[key])
            for key in ("conservative", "maximum_by_right", "upside")
            if options.get(key)
        }
    state = create_property_conversation(
        address=address,
        property_context=property_context,
        zoning_context=deepcopy(
            analysis.get("zoning_context")
            or analysis.get("applicable_zoning")
            or {
                "base_zoning": analysis.get("base_zoning"),
                "redevelopment_plan": analysis.get("redevelopment_plan"),
                "applicable_overlays": analysis.get("applicable_overlays", []),
                "historic_status": analysis.get("historic_status"),
            }
        ),
        verified_rules=deepcopy(
            analysis.get("verified_rules") or analysis.get("extracted_rules") or standards
        ),
        assumptions=_analysis_assumptions(analysis, session_state),
        scenarios=scenarios or deepcopy(analysis.get("development_scenarios") or {}),
        environmental_constraints=deepcopy(analysis.get("environmental_constraints")),
        planning_precedents=deepcopy(analysis.get("planning_precedents") or []),
        applicable_document_ids=deepcopy(
            analysis.get("applicable_document_ids")
            or list(dict.fromkeys(
                item.get("document_id")
                for item in analysis.get("sources", [])
                if item.get("document_id")
            ))
        ),
        development_analysis=deepcopy(analysis),
        session_id=session_id,
        repository=repository,
    )
    state.current_financial_results = deepcopy(
        analysis.get("financial_results") or analysis.get("financial_feasibility") or {}
    )
    state.current_approval_paths = deepcopy(analysis.get("approval_paths") or analysis.get("approval_path") or {})
    state.precedent_summary = deepcopy(analysis.get("precedent_summary"))
    state.calculation_registry = _baseline_calculation_registry(analysis, state)
    repository.save(state)
    store_canonical_state(session_state, state)
    session_state[CONVERSATION_ID_KEY] = state.conversation_id
    session_state[SESSION_ID_KEY] = state.session_id
    session_state.setdefault(PROCESSING_KEY, False)
    return state


def _baseline_calculation_registry(analysis, state):
    registry = deepcopy(analysis.get("calculation_registry") or {})
    for item in analysis.get("development_standards") or []:
        category = item.get("category")
        if category in {"maximum_stories", "maximum_height"} and item.get("value") is not None:
            registry[category] = {
                "result": item["value"], "unit": item.get("unit"),
                "conditions": item.get("conditions", []),
                "source_ids": item.get("source_ids", []),
                "version_id": state.current_version_id,
            }
    for key, item in (analysis.get("calculations") or {}).items():
        registry[key] = {**deepcopy(item), "version_id": state.current_version_id}
    scenario = analysis.get("development_scenario") or {}
    for key in ("estimated_units", "required_parking", "unit_mix", "bedroom_count"):
        if scenario.get(key) is not None:
            registry[key] = {
                "result": deepcopy(scenario[key]),
                "source_ids": scenario.get("source_refs", []),
                "version_id": state.current_version_id,
            }
    for key, value in (analysis.get("financial_feasibility") or {}).items():
        if key in {"net_operating_income", "total_development_cost", "yield_on_cost"}:
            registry[key] = {"result": deepcopy(value), "version_id": state.current_version_id}
    if state.current_approval_paths:
        registry["approval_route"] = {
            "result": deepcopy(state.current_approval_paths),
            "version_id": state.current_version_id,
        }
    registry["supporting_sources"] = deepcopy(analysis.get("sources") or [])
    return registry


def validate_conversation_state_readiness(state):
    return {
        "property_context_ready": bool(state and state.current_address and state.property_context),
        "regulatory_context_ready": bool(state and state.zoning_context and state.verified_rules),
        "scenario_context_ready": bool(state and state.current_scenarios),
        "calculation_context_ready": (
            "fully_ready" if state and len(state.calculation_registry) > 3
            else "partially_ready" if state and state.calculation_registry
            else "not_ready"
        ),
    }


def handle_property_followup_submission(message, session_state, repository=None, *, message_id=None):
    """Single Streamlit submission handler with ownership, dedupe, and state safety.

    Legacy note: PropertyConversationService.handle_follow_up is now reached only
    through answer_current_property_question.
    """
    from src.conversation.service import persist_follow_up
    from src.current_property_question import answer_current_property_question

    clean_message = (message or "").strip()
    if not clean_message:
        return None
    if session_state.get(PROCESSING_KEY):
        return None
    # CurrentPropertyState is the sole Analyze -> Ask/Inquire hand-off.  The
    # older conversation keys are projections retained for existing sessions.
    from src.current_property_state import (
        conversation_projection,
        ensure_feasibility_ready,
        ensure_rules_ready,
        load_current_property_state,
    )

    current_property = load_current_property_state(session_state)
    if current_property is not None:
        if not current_property.lookup_ready:
            session_state[ERROR_KEY] = "Analyze a property first."
            return None
        lowered = clean_message.casefold()
        if any(token in lowered for token in (
            "best value", "more units", "include affordable", "affordable housing overlay",
            "planning board", "parking would be required", "what can i build",
        )):
            current_property = ensure_feasibility_ready(session_state)
        elif any(token in lowered for token in ("stories", "height", "permitted", "parking", "variance", "rule")):
            current_property = ensure_rules_ready(session_state, question=clean_message)
        ensure_property_conversation_state(
            conversation_projection(current_property), session_state
        )
    repository = repository or get_session_repository(session_state)
    conversation_id = session_state.get(CONVERSATION_ID_KEY)
    session_id = session_state.get(SESSION_ID_KEY)
    if not conversation_id or not session_id:
        session_state[ERROR_KEY] = "Analyze a property first."
        return None
    state = repository.get(conversation_id, session_id=session_id)
    if state is None:
        session_state[ERROR_KEY] = "The current property conversation is unavailable. Analyze the property again."
        return None
    if current_property is not None:
        visible_base = (current_property.base_zoning or {}).get("zone")
        conversation_base = state.zoning_context.get("base_zoning")
        if isinstance(conversation_base, dict):
            conversation_base = conversation_base.get("zone")
        if visible_base and conversation_base != visible_base:
            logging.getLogger(__name__).error(
                "Current property state synchronization invariant failed [base_zoning]."
            )
            session_state[ERROR_KEY] = "Internal property-state synchronization error"
            return None
    message_id = message_id or uuid4().hex
    if any(item.get("message_id") == message_id for item in state.chat_history):
        return state
    session_state[PROCESSING_KEY] = True
    session_state.pop(ERROR_KEY, None)
    try:
        updated, response = answer_current_property_question(
            clean_message,
            current_property,
            conversation_state=state,
            message_id=message_id,
        )
        current_property = load_current_property_state(session_state)
        if current_property and not current_property.feasibility_ready and any(
            token in clean_message.casefold()
            for token in ("best value", "more units", "include affordable", "what can i build")
        ):
            missing = current_property.missing_feasibility_inputs
            response.answer += " Pending inputs: " + ", ".join(missing or ["completed feasibility inputs"]) + "."
            response.response_status = "Partially Answered"
        persist_follow_up(repository, updated, response, clean_message, message_id)
        store_canonical_state(session_state, updated)
        return updated, response
    except Exception:
        error_reference = uuid4().hex[:12]
        logging.getLogger(__name__).exception(
            "Property follow-up failed [reference=%s]", error_reference
        )
        session_state[ERROR_KEY] = (
            "An internal error interrupted this answer. "
            f"Reference: {error_reference}."
        )
        raise
    finally:
        session_state[PROCESSING_KEY] = False
