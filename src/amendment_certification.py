from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from src.schemas.amendment_certification import (
    AmendmentCertification,
    AmendmentCertificationSource,
    AmendmentLegalStatus,
)


def certify_registered_amendment(
    document_id: str,
    document: dict[str, Any],
    *,
    search_cutoff: str | None = None,
) -> AmendmentCertification:
    cutoff = search_cutoff or datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    sources = [
        AmendmentCertificationSource.model_validate(source)
        for source in document.get("verification_sources", [])
        if source.get("source_title") and source.get("source_url") and source.get("source_locator")
    ]
    legal_instrument_type = document.get("legal_instrument_type")
    relationship = document.get("amendment_relationship_status")
    adopted = bool(document.get("adopted_date") and relationship == "verified")
    if adopted:
        status = AmendmentLegalStatus.ADOPTED
    elif legal_instrument_type == "resolution_authorizing_preparation":
        status = AmendmentLegalStatus.AUTHORIZED_FOR_PREPARATION
    else:
        status = AmendmentLegalStatus.STATUS_UNKNOWN

    diagnostics: list[str] = []
    if status is AmendmentLegalStatus.AUTHORIZED_FOR_PREPARATION:
        diagnostics.append(
            "authorization resolution located; no adopting ordinance is identified "
            "in registered official evidence"
        )
    if status is not AmendmentLegalStatus.ADOPTED:
        diagnostics.append("proposal excluded from current-rule effective evidence")

    return AmendmentCertification(
        document_id=document_id,
        parent_document_id=document.get("amends_document_id") or document.get("parent_document_id"),
        legal_status=status,
        legal_instrument_type=legal_instrument_type,
        legal_instrument_id=document.get("ordinance_number") or document.get("resolution_number"),
        adoption_date=document.get("adopted_date"),
        effective_date=document.get("effective_date"),
        affected_sections=list(document.get("affected_sections") or []),
        affected_zones=list(document.get("affected_zones") or []),
        supersedes_section_ids=list(document.get("supersedes_section_ids") or []),
        effective_for_current_rule=status is AmendmentLegalStatus.ADOPTED,
        search_scope=[
            "Jersey City official registry metadata",
            "registered official verification_sources",
            "Phase 13C official portal resolution audit",
        ],
        search_cutoff=cutoff,
        sources=sources,
        diagnostics=diagnostics,
    )
