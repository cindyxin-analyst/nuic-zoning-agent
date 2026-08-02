from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from src.agent.question_decomposition import retrieve_question_bundle
from src.agent.schemas import ExtractDevelopmentRulesToolInput
from src.agent.zoning_answer_prompt import build_zoning_answer_prompt
from src.calculations.unit_capacity import estimate_units_from_zoning_calculation
from src.calculations.zoning_calculator import calculate_property_zoning_envelope
from src.document_resolver import resolve_applicable_documents
from src.llm.phase6_artifact_adapter import build_evidence_package_from_phase6_payloads
from src.llm.zoning_rules_service import generate_zoning_rules_from_evidence_package
from src.schemas.evidence_package import EvidencePackage
from src.schemas.unit_capacity import UnitCapacityAssumptions, UnitCapacityCalculationResult
from src.schemas.zoning_calculation import ZoningCalculationResult
from src.schemas.zoning_rules import ZoningRules
from src.tools.address_tool import resolve_address
from src.tools.parcel_tool import resolve_parcel
from src.tools.zoning_tool import get_applicable_zoning


def _build_evidence_package(data: ExtractDevelopmentRulesToolInput) -> EvidencePackage:
    documents = data.documents.documents
    primary = next((item for item in documents if item.source_role == "primary"), None)
    if primary is None:
        raise ValueError("Regulatory documents do not identify a primary document.")

    def record(item: Any) -> dict[str, Any]:
        return {
            "document_id": item.document_id,
            "document_title": item.title,
            "status": item.status,
            "legal_status": item.legal_status,
            "applicable_sections": item.applicable_sections,
            "apply_separately": item.apply_separately,
            "incorporated_into_primary": item.incorporated_into_primary,
            "priority": item.priority,
            "document_type": item.document_type,
            "amends_document_id": item.amends_document_id,
            "amendment_relationship_status": item.amendment_relationship_status,
            "affected_sections": item.affected_sections,
            "affected_zones": item.affected_zones,
            "currency": item.currency,
            "classification": item.classification,
        }

    package = {
        "primary_document": record(primary),
        "supplemental_documents": [
            record(item)
            for item in documents
            if item.source_role not in {"primary", "amendment"}
            and item.text_retrieval_available
        ],
        "amendments": [
            record(item)
            for item in documents
            if item.source_role == "amendment" and item.text_retrieval_available
        ],
        "applicable_document_ids": [item.document_id for item in documents],
        "unavailable_for_text_retrieval": [
            item.document_id for item in documents if not item.text_retrieval_available
        ],
    }
    zoning_result = {
        "redevelopment_plan": data.zoning_context.redevelopment_plan,
        "base_zone": data.zoning_context.base_zone,
        "overlays": data.zoning_context.overlay_zones,
        "zone_name": data.zoning_context.subdistrict,
    }
    retrieval_context = (
        data.zoning_context.subdistrict
        or data.zoning_context.base_zone
    )
    evidence_bundle = retrieve_question_bundle(
        user_question="What are the applicable development standards?",
        document_package=package,
        zone_name=retrieval_context,
    )
    prompt = build_zoning_answer_prompt(zoning_result, evidence_bundle)
    return build_evidence_package_from_phase6_payloads(
        prompt_text=prompt,
        evidence_bundle_payload=evidence_bundle,
        address=data.property_record.normalized_address,
        topics=data.requested_topics,
    )


@dataclass(frozen=True)
class AgentDependencies:
    """Injectable Phase 1–9 functions used by the thin agent tools."""

    resolve_address: Callable[[str], dict[str, Any]] = resolve_address
    resolve_parcel: Callable[[float, float], dict[str, Any]] = resolve_parcel
    get_zoning: Callable[[dict[str, Any]], Any] = get_applicable_zoning
    resolve_documents: Callable[..., Any] = resolve_applicable_documents
    build_evidence_package: Callable[[ExtractDevelopmentRulesToolInput], EvidencePackage] = _build_evidence_package
    extract_rules: Callable[[EvidencePackage], ZoningRules] = generate_zoning_rules_from_evidence_package
    calculate_envelope: Callable[..., ZoningCalculationResult] = calculate_property_zoning_envelope
    calculate_units: Callable[..., UnitCapacityCalculationResult] = estimate_units_from_zoning_calculation
