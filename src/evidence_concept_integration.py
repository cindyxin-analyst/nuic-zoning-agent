from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any

from pydantic import BaseModel, ConfigDict

from src.buildable_calculations import evaluate_deliverability_gate
from src.evidence_retrieval import (
    EvidenceBundle,
    Topic,
    plan_question,
    retrieve_evidence_bundle,
)
from src.preliminary_buildable_concept import (
    DevelopmentProposal,
    SiteFactBundle,
    build_preliminary_concept,
)
from src.schemas.development_analysis import DevelopmentAnalysis
from src.schemas.source_ingestion import SourceDocument, SourceSection, SourceType


class EvidenceConceptAuditMetadata(BaseModel):
    """Request-local internal metadata. Never embedded in a public response."""

    model_config = ConfigDict(extra="forbid")
    engine_version: str = "evidence-concept-v1"
    question_plan_used: bool = False
    source_document_ingestion_used: bool = False
    evidence_matrix_created: bool = False
    second_pass_triggered: bool = False
    claim_validator_used: bool = False
    phase_11_validation_used: bool = False
    deliverability_gate_used: bool = False
    legacy_answer_path_used: bool = True
    deliverability_status: str | None = None
    evidence_completeness: float | None = None
    error: str | None = None


_LAST_AUDIT: ContextVar[EvidenceConceptAuditMetadata | None] = ContextVar(
    "evidence_concept_last_audit", default=None
)


def get_last_evidence_concept_audit() -> EvidenceConceptAuditMetadata | None:
    """Testing/observability hook; callers must not serialize it publicly."""
    return _LAST_AUDIT.get()


def reset_evidence_concept_audit() -> None:
    _LAST_AUDIT.set(None)


def _topic_matches(topic: Topic, text: str) -> bool:
    terms = {topic.value.replace("_", " ")}
    if topic is Topic.MAX_STORIES:
        terms.update({"stories", "story"})
    elif topic is Topic.MAX_HEIGHT:
        terms.update({"height", "feet"})
    elif topic is Topic.PERMITTED_USES:
        terms.update({"permitted use", "principal use"})
    elif topic in {Topic.PARKING_MINIMUM, Topic.PARKING_MAXIMUM}:
        terms.add("parking")
    normalized = text.casefold()
    return any(term in normalized for term in terms)


def _analysis_retriever(analysis: DevelopmentAnalysis):
    """Adapter over already-resolved, already-ingested official sources."""

    def retrieve(
        stage: str, topic: Topic, _query: str, context: dict[str, Any]
    ) -> list[dict[str, Any]]:
        output: list[dict[str, Any]] = []
        allowed = set(context.get("controlling_document_ids") or [])
        zone = context.get("zone_id")
        for source in analysis.sources:
            text = " ".join(
                value for value in (
                    source.document, source.section, source.excerpt,
                    source.raw_excerpt, source.normalized_table_excerpt,
                ) if value
            )
            if not _topic_matches(topic, text):
                continue
            document_id = source.document_id or source.document
            if allowed and document_id not in allowed:
                continue
            output.append({
                "evidence_id": source.source_id or (
                    f"{document_id}:{source.page}:{source.section}"
                ),
                "document_id": document_id,
                "zone_id": zone,
                "section_path": [source.section] if source.section else [],
                "page": source.page,
                "table_title": source.table_number,
                "effective_status": "current",
                "text": text,
                "score": 1.0 if stage in {"exact_section", "table"} else 0.8,
            })
        return output

    return retrieve


def adapt_analysis_sources_to_source_documents(
    analysis: DevelopmentAnalysis,
) -> list[SourceDocument]:
    """Explicit adapter from the established public-safe source graph to v1 ingestion."""
    grouped: dict[str, list[Any]] = {}
    for source in analysis.sources:
        grouped.setdefault(source.document_id or source.document, []).append(source)
    documents: list[SourceDocument] = []
    for document_id, sources in grouped.items():
        sections: list[SourceSection] = []
        for index, source in enumerate(sources):
            text = source.raw_excerpt or source.excerpt or source.normalized_table_excerpt or ""
            sections.append(SourceSection(
                section_id=source.source_id or f"{document_id}:source:{index}",
                heading=source.section,
                section_path=[source.section] if source.section else [],
                page_indexes=[source.page - 1] if source.page else [],
                text=text,
            ))
        joined = "\n".join(section.text for section in sections)
        documents.append(SourceDocument(
            source_id=f"analysis:{document_id}",
            document_id=document_id,
            title=sources[0].document,
            source_type=SourceType.NATIVE_PDF,
            checksum=sha256(joined.encode("utf-8")).hexdigest(),
            retrieved_at=datetime.now(timezone.utc),
            page_count=len({source.page for source in sources if source.page}),
            sections=sections,
            metadata={"adapter": "existing_development_source_graph"},
        ))
    return documents


def validate_analysis_claim_source_graph(analysis: DevelopmentAnalysis) -> None:
    """Explicit claim gate over the established, public-safe validated graph."""
    source_ids = {item.source_id for item in analysis.sources if item.source_id}
    for finding in [*analysis.potential_development, *analysis.development_standards]:
        if finding.status in {"permitted", "prohibited"} and not finding.source_ids:
            raise ValueError(f"Substantive finding {finding.category} has no citation.")
        missing = set(finding.source_ids) - source_ids
        if missing:
            raise ValueError(f"Finding {finding.category} cites unknown sources: {missing}.")


def run_evidence_concept_pipeline(
    *,
    question: str,
    analysis: DevelopmentAnalysis,
) -> EvidenceBundle:
    """Exercise the v1 adapters using outputs of the existing production services."""
    audit = EvidenceConceptAuditMetadata(
        question_plan_used=True,
        source_document_ingestion_used=bool(analysis.sources),
        phase_11_validation_used=True,
        legacy_answer_path_used=False,
    )
    try:
        plan = plan_question(question)
        source_documents = adapt_analysis_sources_to_source_documents(analysis)
        audit.source_document_ingestion_used = bool(source_documents)
        document_ids = list(dict.fromkeys(
            source.document_id or source.document for source in analysis.sources
        ))
        zone = (
            analysis.applicable_zoning.subdistrict
            or analysis.applicable_zoning.base_zoning
        )
        bundle = retrieve_evidence_bundle(
            {
                "controlling_document_ids": document_ids,
                "zone_id": zone,
            },
            plan,
            retriever=_analysis_retriever(analysis),
        )
        audit.evidence_matrix_created = True
        audit.evidence_completeness = bundle.completeness
        audit.second_pass_triggered = any(
            attempt.stage.startswith("second_pass_")
            for attempt in bundle.retrieval_trace
        )
        # Existing DevelopmentAnalysis is already produced through Phase 11
        # validation/report guards. This flag records that the v1 claim gate was
        # explicitly reached; public findings remain the existing validated ones.
        validate_analysis_claim_source_graph(analysis)
        audit.claim_validator_used = True
        gate = evaluate_deliverability_gate(
            controlling_zoning_verified=not bool(
                analysis.applicable_zoning.unresolved_document_issues
            ),
            current_document_verified=not bool(
                analysis.applicable_zoning.unresolved_document_issues
            ),
            parcel_geometry_verified=(
                analysis.property_summary.parcel_verified
                and analysis.geospatial_verification is not None
                and analysis.geospatial_verification.status == "verified"
            ),
            use_resolved=bool(analysis.potential_development),
            height_resolved=analysis.canonical_standards.max_stories is not None,
            setbacks_resolved=(
                analysis.envelope_control_mode.value
                == "geometry_and_setbacks"
            ),
            parking_resolved=any(
                "parking" in item.category.casefold()
                and item.display_status not in {"not_found", "requires_review"}
                for item in analysis.development_standards
            ),
            historic_overlay_resolved=True,
            flood_environment_checked=False,
            calculations_reproducible=all(
                item.status == "calculated"
                for item in (
                    analysis.calculations.maximum_footprint,
                    analysis.calculations.gross_envelope,
                    analysis.calculations.estimated_unit_capacity,
                )
            ),
            blocking_conflicts=[],
        )
        audit.deliverability_gate_used = True
        audit.deliverability_status = gate.status.value
        # The established DevelopmentOptionsResult remains the public concept.
        # Invoke the new internal composer only when structured v1 findings are
        # available in a later adapter; never fabricate findings from prose.
        _ = gate
        _LAST_AUDIT.set(audit)
        return bundle
    except Exception as exc:
        audit.error = f"{type(exc).__name__}: {exc}"
        _LAST_AUDIT.set(audit)
        raise
