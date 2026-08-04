from __future__ import annotations

from typing import Any

from src.property_question_topics import (
    classify_question_topics,
    is_development_analysis_question,
    normalize_property_question,
)
from src.property_qa import answer_property_question
from src.schemas.property_question_response import (
    PropertyQuestionResponse,
    QuestionResponseType,
)
from src.schemas.development_analysis import DevelopmentAnalysis
from src.services.development_analysis_service import (
    build_development_analysis,
    compose_preliminary_development_analysis,
    generate_development_analysis,
)
from src.document_resolver import resolve_applicable_documents
from src.validation import ValidationResult, ValidationStatus
from src.property_qa import property_context_from_demo_result
from src.regulatory_routing import determine_regulatory_route
from src.schemas.regulatory_routing import RegulatoryRoute
from src.agent.orchestrator import resolve_property_zoning
from src.evidence_concept_integration import (
    reset_evidence_concept_audit,
    run_evidence_concept_pipeline,
)
from src.preliminary_buildable_concept import CONCEPT_FEATURE_FLAG
from src.evidence_shadow import (
    reset_shadow_difference,
    run_shadow_comparison,
    shadow_mode_enabled,
)
from src.golden_gate import evaluate_production_golden_gate
import os
import re


def classify_property_question_intent(
    question: str, *, intent_override: str | None = None
) -> QuestionResponseType:
    if intent_override is not None:
        if intent_override not in {"general_property_qa", "development_analysis"}:
            raise ValueError("Unsupported property-question intent override.")
        return intent_override
    return "development_analysis" if is_development_analysis_question(question) else "general_property_qa"


def answer_unified_property_question(
    *,
    address: str,
    question: str,
    intent_override: str | None = None,
    zoning_context: dict[str, Any] | None = None,
    development_analysis: dict[str, Any] | DevelopmentAnalysis | None = None,
) -> PropertyQuestionResponse:
    reset_evidence_concept_audit()
    reset_shadow_difference()
    intent = classify_property_question_intent(
        question, intent_override=intent_override
    )
    common = {
        "question": question.strip(),
        "normalized_question": normalize_property_question(question),
        "address": address,
        "classified_topics": classify_question_topics(question),
    }
    # Intent selection precedes general-QA context validation. A canonical
    # Phase 16 result is already scoped to this property and must never be
    # replaced by a second address lookup.
    if intent == "development_analysis" and development_analysis is not None:
        existing = DevelopmentAnalysis.model_validate(development_analysis)
        current_address = _address_key(address)
        analysis_address = _address_key(existing.property_summary.normalized_address)
        if current_address != analysis_address:
            raise ValueError(
                "EXISTING_DEVELOPMENT_ANALYSIS_ADDRESS_MISMATCH: the saved analysis "
                "does not belong to the current property"
            )
        analysis = compose_preliminary_development_analysis(
            existing, question
        )
        return PropertyQuestionResponse(
            response_type="development_analysis",
            **common,
            development_analysis=analysis,
            supporting_sources=analysis.sources,
        )
    if zoning_context is None:
        property_record, zoning_record = resolve_property_zoning(address)
    else:
        property_record, zoning_record = property_context_from_demo_result(
            zoning_context, address=address
        )
    route = determine_regulatory_route(zoning_record)
    if route.route_type is RegulatoryRoute.UNRESOLVED:
        return PropertyQuestionResponse(
            response_type="regulatory_route_unresolved",
            **common,
            answer=route.reason,
            route_diagnostic=route.reason,
        )
    concept_v1_enabled = os.getenv(CONCEPT_FEATURE_FLAG) == "1"
    gate = evaluate_production_golden_gate(
        buildable_concept_requested=concept_v1_enabled and intent == "development_analysis"
    )
    concept_allowed = concept_v1_enabled and gate.decision == "allowed"
    if intent == "development_analysis" and gate.decision != "blocked":
        if zoning_context is not None:
            resolution = resolve_applicable_documents(
                property_record=property_record,
                zoning_record=zoning_record,
            )
            generated = build_development_analysis(
                address=address,
                property_record=property_record,
                zoning_record=zoning_record,
                applicable_documents=resolution,
                validation_result=ValidationResult(
                    status=ValidationStatus.PASSED_WITH_WARNINGS,
                    report_generation_allowed=True,
                    blocking_issue_count=0,
                    warning_count=1,
                    verified_fields=["parcel", "lot_area_sqft"] if property_record.lot_area_sqft is not None else [],
                    verified_assertions=[],
                    verified_assertion_ids=[],
                ),
                include_indexed_base_zone_assertions=True,
            )
        else:
            generated = generate_development_analysis(address)
        analysis = compose_preliminary_development_analysis(
            generated, question
        )
        if shadow_mode_enabled():
            run_shadow_comparison(
                legacy_status=analysis.analysis_status,
                legacy_topics={
                    item.category: item.finding
                    for item in [
                        *analysis.potential_development,
                        *analysis.development_standards,
                    ]
                },
                new_engine=lambda: run_evidence_concept_pipeline(
                    question=question, analysis=analysis
                ),
            )
        elif concept_allowed:
            run_evidence_concept_pipeline(question=question, analysis=analysis)
        return PropertyQuestionResponse(
            response_type=intent,
            **common,
            development_analysis=analysis,
            supporting_sources=analysis.sources,
        )
    general = answer_property_question(
        address=address,
        question=question,
        property_record=property_record,
        zoning_record=zoning_record,
    )
    return PropertyQuestionResponse(
        response_type=(
            "general_property_qa"
            if intent == "development_analysis" and gate.decision == "blocked"
            else intent
        ),
        **common,
        answer=general.answer,
        general_property_qa=general,
    )


def _address_key(value: str) -> str:
    """Compare public address labels without weakening property ownership checks."""
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()
