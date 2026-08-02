from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.planning_precedents.decision import ROLE_RANK, resolve_case_decision
from src.schemas.planning_precedent import (
    ApprovalCondition, CrossDocumentConflict, PrecedentCase,
    NumericFieldLineage, PlanningSourceCitation, PrecedentReliefRequest,
    PrecedentSourceDocument,
)


NUMERIC_FIELDS = (
    "lot_area_sqft", "lot_width_ft", "lot_depth_ft", "proposed_units",
    "proposed_stories", "proposed_height_ft", "proposed_gfa_sqft",
    "proposed_lot_coverage_percent", "proposed_building_coverage_percent",
    "proposed_parking_spaces", "proposed_bicycle_spaces", "proposed_commercial_sqft",
)


def _field_candidates(raw_documents: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    output = []
    for raw in raw_documents:
        extracted = raw.get("extracted_fields", {})
        value = extracted.get(field)
        if value is None: continue
        entry = value if isinstance(value, dict) else {"value": value}
        output.append({
            "value": entry.get("value"), "unit": entry.get("unit"),
            "page": entry.get("page"), "section": entry.get("section"),
            "excerpt": entry.get("excerpt"), "document_id": raw.get("document_id"),
            "authority_role": raw.get("authority_role", "application_form"),
            "date": raw.get("adoption_date") or raw.get("publication_date"),
        })
    return output


def _resolve_field(raw_documents: list[dict[str, Any]], field: str) -> tuple[Any, CrossDocumentConflict | None]:
    candidates = _field_candidates(raw_documents, field)
    if not candidates: return None, None
    candidates.sort(key=lambda item: (
        ROLE_RANK.get(item["authority_role"], 99),
        str(item["date"] or ""), str(item["document_id"]),
    ))
    values = list(dict.fromkeys(item["value"] for item in candidates))
    winner = candidates[0]
    if len(values) == 1: return winner["value"], None
    controlling_rank = ROLE_RANK.get(winner["authority_role"], 99)
    equally_controlling = [
        item for item in candidates if ROLE_RANK.get(item["authority_role"], 99) == controlling_rank
    ]
    unresolved = len({item["value"] for item in equally_controlling}) > 1
    return (
        None if unresolved else winner["value"],
        CrossDocumentConflict(
            field_name=field, candidate_values=values,
            source_document_ids=[str(item["document_id"]) for item in candidates],
            resolution_status="unresolved" if unresolved else "resolved_by_document_authority",
            resolved_value=None if unresolved else winner["value"],
            reason=("Equally authoritative documents conflict."
                    if unresolved else "Final/higher-role case document controls the current precedent summary."),
        ),
    )


def extract_precedent_case(
    application_record: dict[str, Any], documents: list[PrecedentSourceDocument],
    raw_documents: list[dict[str, Any]],
) -> PrecedentCase:
    values: dict[str, Any] = {}
    conflicts = []
    numeric_lineage: dict[str, NumericFieldLineage] = {}
    for field in NUMERIC_FIELDS:
        value, conflict = _resolve_field(raw_documents, field)
        values[field] = value
        if conflict: conflicts.append(conflict)
        if value is not None:
            candidates = _field_candidates(raw_documents, field)
            controlling = next((item for item in candidates if item["value"] == value), None)
            if controlling:
                numeric_lineage[field] = NumericFieldLineage(
                    value=value, unit=controlling["unit"],
                    source_document_id=str(controlling["document_id"]),
                    source_page=controlling["page"], source_section=controlling["section"],
                    source_excerpt=controlling["excerpt"] or f"{field}: {value}",
                    verification_status=(
                        "Verified" if controlling["authority_role"] in {
                            "final_memorializing_resolution", "final_adopted_resolution",
                            "official_board_decision", "final_approved_plan",
                        } else "Reported in application material"
                    ),
                )
    decision = resolve_case_decision(
        documents, case_number=application_record.get("case_number"),
        address=application_record.get("address"), block=application_record.get("block"),
        lots=application_record.get("lots"), board_type=application_record.get("board_type"),
    )
    def relief(kind: str) -> list[PrecedentReliefRequest]:
        output = []
        for raw in raw_documents:
            for item in raw.get(kind, []):
                output.append(PrecedentReliefRequest(
                    **item, source_document_id=item.get("source_document_id") or raw["document_id"]
                ))
        return output
    conditions = []
    controlling = decision.get("controlling_document_id")
    for raw in raw_documents:
        if raw.get("document_id") != controlling: continue
        conditions.extend(ApprovalCondition(
            **item, source_document_id=item.get("source_document_id") or raw["document_id"]
        ) for item in raw.get("approval_conditions", []))
    warnings = []
    unresolved = [item for item in conflicts if item.resolution_status == "unresolved"]
    if unresolved: warnings.append("Unresolved cross-document conflicts require manual review.")
    if decision["final_decision_status"] == "Not Verified":
        warnings.append("FINAL_DECISION_NOT_VERIFIED")
    initial_units = next((item["value"] for item in _field_candidates(raw_documents, "proposed_units")
                          if item["authority_role"] in {"application_form", "applicant_narrative"}), None)
    raw_by_id = {str(item.get("document_id")): item for item in raw_documents}
    citations = []
    for document in documents:
        raw = raw_by_id.get(document.document_id, {})
        excerpt = str(
            raw.get("relevant_excerpt") or document.decision_language
            or raw.get("content_preview") or document.title
        ).strip()
        citations.append(PlanningSourceCitation(
            source_id=str(raw.get("source_id") or application_record.get("source_id") or "jersey_city_planning"),
            document_id=document.document_id, source_title=document.title,
            source_type="pdf" if raw.get("content_type", "application/pdf") == "application/pdf" else "dataset",
            pdf_page_number=(int(raw.get("source_page") or 1)
                             if raw.get("content_type", "application/pdf") == "application/pdf" else None),
            section_path=[str(raw.get("source_section"))] if raw.get("source_section") else [],
            excerpt=excerpt, case_number=application_record.get("case_number"),
            board=application_record.get("board_type"), document_type=document.document_type,
            authority_role=document.authority_role, decision_date=document.adoption_date,
        ))
    return PrecedentCase(
        case_id=application_record["case_id"], case_number=application_record.get("case_number"),
        address=application_record.get("address"), normalized_address=application_record.get("normalized_address"),
        block=application_record.get("block"), lots=application_record.get("lots", []),
        latitude=application_record.get("latitude"), longitude=application_record.get("longitude"),
        geometry=application_record.get("geometry"), geometry_crs=application_record.get("geometry_crs"),
        board_type=application_record.get("board_type"), application_type=application_record.get("application_type"),
        application_date=application_record.get("application_date"),
        hearing_dates=application_record.get("hearing_dates", []),
        decision_date=decision["decision_date"], zoning_district=application_record.get("zoning_district"),
        redevelopment_plan=application_record.get("redevelopment_plan"),
        overlay_zones=application_record.get("overlay_zones", []),
        historic_status=application_record.get("historic_status"),
        existing_use=application_record.get("existing_use", []),
        proposed_use=application_record.get("proposed_use", []),
        proposed_units_initial=initial_units, requested_variances=relief("requested_variances"),
        requested_deviations=relief("requested_deviations"),
        requested_waivers=relief("requested_waivers"),
        staff_recommendation=application_record.get("staff_recommendation"),
        staff_recommendation_status=application_record.get("staff_recommendation_status"),
        final_decision=decision["final_decision"],
        final_decision_status=decision["final_decision_status"],
        approval_conditions=conditions, source_documents=documents,
        source_citations=citations, numeric_lineage=numeric_lineage,
        conflicts=conflicts, extraction_status=(
            "Requires Manual Review" if unresolved else
            "Partially Validated" if decision["final_decision_status"] == "Not Verified" else "Validated"
        ),
        extraction_confidence="low" if unresolved else "medium" if decision["final_decision_status"] == "Not Verified" else "high",
        validation_warnings=warnings, indexed_at=datetime.now(timezone.utc),
        **values,
    )
