from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.schemas.documents import ApplicableDocumentResolution, DocumentType


class RetrievalScopeViolation(RuntimeError):
    """Evidence crossed the applicable-document boundary."""


class ApplicableDocumentScope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    property_identifier: str | None = None
    normalized_address: str | None = None
    applicable_document_ids: tuple[str, ...]
    base_zoning_document_ids: tuple[str, ...] = ()
    redevelopment_document_ids: tuple[str, ...] = ()
    overlay_document_ids: tuple[str, ...] = ()
    historic_document_ids: tuple[str, ...] = ()
    amendment_document_ids: tuple[str, ...] = ()
    general_document_ids: tuple[str, ...] = ()
    unresolved_document_types: tuple[str, ...] = ()
    resolution_warnings: tuple[str, ...] = ()
    resolver_status: str

    @model_validator(mode="after")
    def validate_canonical_ids(self) -> "ApplicableDocumentScope":
        values = self.applicable_document_ids
        if len(values) != len(set(values)):
            raise ValueError("applicable_document_ids must be unique")
        if any(not value.strip() for value in values):
            raise ValueError("applicable_document_ids cannot contain blank IDs")
        return self

    @property
    def allowed_document_ids(self) -> frozenset[str]:
        return frozenset(self.applicable_document_ids)

    @property
    def retrieval_filter(self) -> dict[str, list[str]]:
        return {"document_ids": list(self.applicable_document_ids)}


class RetrievalScopeValidationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_valid: bool
    allowed_document_ids: list[str] = Field(default_factory=list)
    retrieved_document_ids: list[str] = Field(default_factory=list)
    rejected_chunk_ids: list[str] = Field(default_factory=list)
    rejected_document_ids: list[str] = Field(default_factory=list)
    violations: list[str] = Field(default_factory=list)


def scope_from_resolution(
    resolution: ApplicableDocumentResolution,
    *,
    property_identifier: str | None = None,
) -> ApplicableDocumentScope:
    documents = [
        item
        for item in resolution.applicable_documents
        if item.document_type is not DocumentType.OFFICIAL_MAP
        and item.amendment_relationship_status not in {"unverified", "unresolved"}
    ]

    def ids(*types: DocumentType) -> tuple[str, ...]:
        return tuple(
            item.document_id for item in documents if item.document_type in set(types)
        )

    applicable = tuple(dict.fromkeys(item.document_id for item in documents))
    warnings = tuple(
        dict.fromkeys(
            [
                *resolution.unresolved_contexts,
                *(
                    ["No verified applicable regulatory documents were resolved for this property."]
                    if not applicable
                    else []
                ),
            ]
        )
    )
    return ApplicableDocumentScope(
        property_identifier=property_identifier,
        normalized_address=resolution.address,
        applicable_document_ids=applicable,
        base_zoning_document_ids=ids(DocumentType.BASE_ZONING_ORDINANCE),
        redevelopment_document_ids=ids(DocumentType.REDEVELOPMENT_PLAN),
        overlay_document_ids=ids(DocumentType.OVERLAY_REGULATION),
        historic_document_ids=ids(DocumentType.HISTORIC_DISTRICT_REGULATION),
        amendment_document_ids=ids(DocumentType.REDEVELOPMENT_PLAN_AMENDMENT),
        unresolved_document_types=tuple(resolution.unresolved_contexts),
        resolution_warnings=warnings,
        resolver_status="resolved" if applicable else "unresolved",
    )


def validate_retrieved_chunks(
    chunks: Sequence[Mapping[str, Any]],
    *,
    allowed_document_ids: Collection[str],
    raise_on_violation: bool = True,
) -> RetrievalScopeValidationResult:
    allowed = frozenset(allowed_document_ids)
    retrieved: list[str] = []
    rejected_chunks: list[str] = []
    rejected_documents: list[str] = []
    violations: list[str] = []
    for position, chunk in enumerate(chunks):
        chunk_id = str(chunk.get("chunk_id") or f"<position:{position}>")
        document_id = chunk.get("document_id")
        if not isinstance(document_id, str) or not document_id.strip():
            rejected_chunks.append(chunk_id)
            violations.append(f"chunk {chunk_id} has no canonical document_id")
        else:
            retrieved.append(document_id)
            if document_id not in allowed:
                rejected_chunks.append(chunk_id)
                rejected_documents.append(document_id)
                violations.append(
                    f"chunk {chunk_id} belongs to out-of-scope document {document_id}"
                )
    result = RetrievalScopeValidationResult(
        is_valid=not violations,
        allowed_document_ids=sorted(allowed),
        retrieved_document_ids=sorted(set(retrieved)),
        rejected_chunk_ids=list(dict.fromkeys(rejected_chunks)),
        rejected_document_ids=sorted(set(rejected_documents)),
        violations=violations,
    )
    if violations and raise_on_violation:
        raise RetrievalScopeViolation("; ".join(violations))
    return result


def validate_answer_evidence(
    *,
    sources: Sequence[Any],
    claims: Sequence[Any],
    retrieved_chunks: Sequence[Mapping[str, Any]],
    allowed_document_ids: Collection[str],
) -> None:
    allowed = frozenset(allowed_document_ids)
    retrieved_ids = {
        str(item["chunk_id"])
        for item in retrieved_chunks
        if item.get("chunk_id") and item.get("document_id") in allowed
    }
    citations: set[int] = set()
    for source in sources:
        if getattr(source, "document_id", None) not in allowed:
            raise RetrievalScopeViolation("final source uses an out-of-scope document")
        indexes = set(getattr(source, "source_indexes", ()) or ())
        if not indexes or not indexes <= retrieved_ids:
            raise RetrievalScopeViolation(
                "final source is not bound to a chunk retrieved for this request"
            )
        citations.add(getattr(source, "citation_number"))
    for claim in claims:
        claim_citations = set(getattr(claim, "citation_numbers", ()) or ())
        indexes = set(getattr(claim, "source_indexes", ()) or ())
        if not claim_citations or not indexes:
            raise RetrievalScopeViolation("answered claim has no evidence")
        if not claim_citations <= citations or not indexes <= retrieved_ids:
            raise RetrievalScopeViolation("answered claim contains unverified evidence")
