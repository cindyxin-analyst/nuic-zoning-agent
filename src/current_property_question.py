"""Canonical intent-first question service for the current property."""

from __future__ import annotations

import re
from typing import Any

from src.current_property_state import build_property_question_context
from src.property_question_topics import is_development_analysis_question, normalize_property_question
from src.schemas.current_property import (
    CurrentPropertyAnswer,
    CurrentPropertyQuestionIntent,
    CurrentPropertyState,
)


def classify_current_property_question(question: str) -> CurrentPropertyQuestionIntent:
    text = normalize_property_question(question)
    if is_development_analysis_question(question):
        return CurrentPropertyQuestionIntent.WHAT_CAN_I_BUILD
    if re.search(
        r"\b(base|current) zoning\b|\bzoning district\b|"
        r"\bredevelopment plan (apply|applies|applicable)\b|"
        r"\bhistoric district\b|\boverlays? (detected|apply|applicable)\b|"
        r"\bwhich zoning contexts?\b|\bblock and lot\b|\bparcel area\b|"
        r"\b(?:which|what) regulatory documents? (?:apply|applicable)\b",
        text,
    ):
        return CurrentPropertyQuestionIntent.PROPERTY_LOOKUP
    if re.search(
        r"\bstor(?:y|ies|eys?)\b|\bheight\b|\buses? (?:are )?(?:allowed|permitted)\b|"
        r"\bparking\b|\bsetbacks?\b|\bvariance\b|\bdeviation\b",
        text,
    ):
        return CurrentPropertyQuestionIntent.REGULATORY_RULE
    if re.search(
        r"\bmore units\b|\bbest (?:value|option)\b|\bcapacity\b|"
        r"\bfinancial(?:ly)? feasible\b|\bconservative\b|\bupside\b",
        text,
    ):
        return CurrentPropertyQuestionIntent.FEASIBILITY
    return CurrentPropertyQuestionIntent.PLANNING_FOLLOWUP


def answer_current_property_question(
    question: str,
    state: CurrentPropertyState | None,
    runtime_context: Any = None,
    *,
    conversation_state: Any = None,
    message_id: str | None = None,
):
    """Answer from one canonical projection; callers only render the result.

    Conversation follow-ups retain their deterministic scenario/calculation engine,
    while Ask and Inquire share this intent boundary and property projection.
    """
    del runtime_context  # Runtime advancement remains in the existing ensure_* services.
    intent = classify_current_property_question(question)
    if conversation_state is not None and state is None:
        # Backward-compatible conversations created before CurrentPropertyState
        # was introduced still use the same canonical service boundary.
        from src.conversation.service import PropertyConversationService
        return PropertyConversationService.handle_follow_up(
            conversation_state, question, message_id=message_id
        )
    if state is None:
        raise ValueError("CURRENT_PROPERTY_STATE_NOT_READY")
    context = build_property_question_context(state)

    if conversation_state is not None:
        from src.conversation.service import PropertyConversationService

        # Refresh the conversation's public zoning projection before its existing
        # deterministic rule/feasibility handler runs.
        conversation_state.current_address = state.normalized_address
        conversation_state.zoning_context = context.as_demo_result()
        conversation_state.verified_rules = dict(context.extracted_rules)
        if context.development_analysis:
            conversation_state.current_development_analysis = dict(context.development_analysis)
        if context.development_scenarios:
            conversation_state.current_scenarios = dict(context.development_scenarios)
        return PropertyConversationService.handle_follow_up(
            conversation_state, question, message_id=message_id
        )

    if intent is CurrentPropertyQuestionIntent.PROPERTY_LOOKUP:
        return _answer_property_lookup(question, context)

    from src.unified_property_question import answer_unified_property_question

    if intent in {
        CurrentPropertyQuestionIntent.WHAT_CAN_I_BUILD,
        CurrentPropertyQuestionIntent.REGULATORY_RULE,
    }:
        return answer_unified_property_question(
            address=state.normalized_address,
            question=question,
            zoning_context=context.as_demo_result(),
            development_analysis=context.development_analysis,
        )

    return CurrentPropertyAnswer(
        intent=intent,
        headline="Preliminary property planning answer",
        direct_answer=(
            "This question is answered from the saved property analysis. "
            "Open Inquire About This Property for scenario comparisons and planning follow-ups."
        ),
        verified_facts=_context_facts(context),
        assumptions=["No new property fact or regulatory standard was inferred."],
        missing_inputs=list(state.missing_feasibility_inputs),
        supporting_sources=_source_labels(context.applicable_documents),
        partial=True,
        confidence="requires review",
    )


def _answer_property_lookup(question: str, context) -> CurrentPropertyAnswer:
    text = normalize_property_question(question)
    facts = _context_facts(context)
    zone = " ".join(
        item for item in (context.base_zone, context.base_zone_name) if item
    ).strip()
    if "zoning" in text and zone:
        direct = f"The property is in the {zone} District."
    elif "redevelopment" in text:
        plan = context.redevelopment_plan or {}
        name = plan.get("plan") if isinstance(plan, dict) else plan
        direct = (
            f"The applicable redevelopment plan is {name}."
            if name else
            "No redevelopment plan was detected in the successfully queried official layers."
        )
    elif "historic" in text:
        direct = (
            f"The resolved historic context is {context.historic_context}."
            if context.historic_context else
            "No historic district was detected in the successfully queried official layers."
        )
    elif "overlay" in text:
        direct = (
            "The detected overlays are " + ", ".join(map(str, context.overlays)) + "."
            if context.overlays else
            "No mapped overlay was detected in the successfully queried official layers."
        )
    elif "block and lot" in text:
        block = context.parcel_context.get("block")
        lot = context.parcel_context.get("lot")
        direct = (
            f"The parcel is Block {block}, Lot {lot}."
            if block and lot else "The block and lot are unresolved in the current property record."
        )
    elif "parcel area" in text:
        area = context.parcel_context.get("lot_area_sqft") or context.parcel_context.get("area_sqft")
        direct = (
            f"The verified parcel area is {float(area):,.0f} square feet."
            if area is not None else "The parcel area is unresolved in the current property record."
        )
    elif "document" in text:
        labels = _source_labels(context.applicable_documents)
        direct = (
            "The applicable regulatory documents are " + "; ".join(labels) + "."
            if labels else "No applicable regulatory document is resolved in the current property record."
        )
    else:
        direct = facts[0] if facts else "The requested property fact is unresolved."
    return CurrentPropertyAnswer(
        intent=CurrentPropertyQuestionIntent.PROPERTY_LOOKUP,
        headline="Verified property context",
        direct_answer=direct,
        verified_facts=facts,
        supporting_sources=_source_labels(context.applicable_documents),
        partial=not bool(facts),
        confidence="verified property lookup" if facts else "unresolved",
    )


def _context_facts(context) -> list[str]:
    facts: list[str] = []
    zone = " ".join(item for item in (context.base_zone, context.base_zone_name) if item).strip()
    if zone:
        facts.append(f"Base zoning: {zone}.")
    plan = context.redevelopment_plan or {}
    plan_name = plan.get("plan") if isinstance(plan, dict) else plan
    facts.append(
        f"Redevelopment plan: {plan_name}." if plan_name
        else "No redevelopment plan was detected in the successfully queried official layers."
    )
    if context.overlays:
        facts.append("Mapped overlays: " + ", ".join(map(str, context.overlays)) + ".")
    if context.historic_context:
        facts.append(f"Historic context: {context.historic_context}.")
    block = context.parcel_context.get("block")
    lot = context.parcel_context.get("lot")
    if block or lot:
        facts.append(f"Parcel: Block {block or 'unresolved'}, Lot {lot or 'unresolved'}.")
    area = context.parcel_context.get("lot_area_sqft") or context.parcel_context.get("area_sqft")
    if area is not None:
        facts.append(f"Parcel area: {float(area):,.0f} square feet.")
    return facts


def _source_labels(documents: list[dict[str, Any]]) -> list[str]:
    labels: list[str] = []
    for document in documents:
        label = document.get("title") or document.get("document") or document.get("document_id")
        if label and str(label) not in labels:
            labels.append(str(label))
    return labels
