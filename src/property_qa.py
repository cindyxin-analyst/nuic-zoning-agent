from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any
from uuid import uuid5, NAMESPACE_URL

from src.base_zoning_pipeline import answer_base_zoning_question
from src.property_question_topics import PropertyQuestionTopic, classify_question_topics
from src.document_resolver import load_registry, normalize_lookup_key, resolve_applicable_documents
from src.schemas.base_zoning import TopicReadinessStatus
from src.schemas.documents import ApplicableDocument, DocumentType
from src.schemas.property import PropertyRecord, ZoningRecord
from src.schemas.property_qa import (
    AnswerClaim,
    ExcludedDocument,
    PropertyQuestionResolutionMode,
    PropertyContextSummary,
    UnifiedAnswerStatus,
    UnifiedAuditMetadata,
    UnifiedPropertyQuestionRequest,
    UnifiedPropertyQuestionResponse,
    UnifiedSupportingSource,
    UnifiedTopicResult,
    RelevantSourceExcerpt,
)
from src.schemas.in_memory_documents import DocumentAcquisitionMode, DocumentAcquisitionRecord
from src.official_document_memory_loader import OfficialDocumentFetchError, load_official_document_in_memory
from src.in_memory_document_retrieval import chunk_in_memory_document, search_in_memory_chunks
from src.rdp_rule_extractor import extract_rdp_rules
from src.schemas.rdp_rules import RdpDevelopmentRule, RdpRuleTopic
from src.zone_regulation_pipeline import (
    ZoneBundleRetrievalError,
    build_zone_rule_set,
    compose_zone_rule_answer,
    retrieve_zone_regulation_bundle,
)
from src.retrieval_scope import RetrievalScopeError, resolve_retrieval_scope
from src.zoning_retrieval import search_chunks
from src.evidence_guardrails import (
    RetrievalScopeViolation,
    scope_from_resolution,
    validate_answer_evidence,
    validate_retrieved_chunks,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PHASE14_FIXTURE_PATH = PROJECT_ROOT / "data" / "production_audit_fixtures" / "phase14_base_zoning_addresses.json"
ZONING_CASES_PATH = PROJECT_ROOT / "data" / "zoning_test_cases.json"

QUESTION_QUERIES = {
    "development_potential": "permitted uses height stories coverage setbacks parking accessory variance procedure",
    "permitted_uses": "permitted principal uses land use permitted uses",
    "conditional_uses": "conditional uses specially permitted uses approval",
    "height": "maximum building height feet stories",
    "stories": "maximum stories building stories",
    "lot_coverage": "maximum lot coverage building coverage",
    "setbacks": "front side rear yard setback",
    "parking": "parking requirements required spaces loading bicycle",
    "accessory_structures": "accessory structures accessory uses fences walls",
    "nonconforming": "nonconforming use structure lot continuation abandonment",
    "procedures": "zoning permit site plan conditional use variance waiver approval",
    "variance": "variance waiver deviation approval",
    "historic": "historic district preservation design standards certificate",
    "overlay": "overlay district requirements restrictions",
    "general": "zoning development requirements permitted uses height parking",
    "principal_permitted_uses": "permitted principal uses permitted uses allowed uses residential commercial mixed use",
    "maximum_building_height": "maximum building height height limit maximum height feet ft",
    "maximum_stories": "maximum stories number of stories building stories story limit floors",
    "minimum_front_yard": "front yard front-yard setback minimum front yard building setback street line",
    "minimum_side_yard": "side yard minimum side yard side-yard setback",
    "minimum_rear_yard": "rear yard minimum rear yard rear-yard setback building stepback",
    "maximum_building_coverage": "building coverage maximum building coverage percentage building footprint",
    "maximum_lot_coverage": "lot coverage maximum lot coverage percentage of lot",
    "floor_area_ratio": "floor area ratio FAR",
    "residential_density": "residential density dwelling units per acre units per acre maximum dwelling units",
    "minimum_lot_area": "minimum lot area square feet",
    "minimum_lot_width": "minimum lot width feet",
    "accessory_uses": "accessory uses accessory use",
    "site_plan_review": "site plan review application approval",
    "planning_board_review": "Planning Board review approval application",
    "variance_or_deviation": "variance deviation waiver hardship Planning Board",
}
RDP_DEVELOPMENT_TOPICS = [
    "principal_permitted_uses", "conditional_uses", "maximum_building_height", "maximum_stories",
    "minimum_front_yard", "minimum_side_yard", "minimum_rear_yard",
    "maximum_building_coverage", "maximum_lot_coverage", "floor_area_ratio", "residential_density",
    "parking", "accessory_uses", "accessory_structures", "site_plan_review", "variance_or_deviation",
]


class PropertyQAError(Exception):
    """Raised when unified property Q&A cannot be completed safely."""


def load_redevelopment_plan_preview(
    *, property_record: PropertyRecord, zoning_record: ZoningRecord
):
    """Resolve and load the controlling RDP for the existing unified property context."""
    if not zoning_record.redevelopment_plan:
        return None
    resolution=resolve_applicable_documents(property_record=property_record,zoning_record=zoning_record)
    document=next((item for item in resolution.applicable_documents if item.document_type is DocumentType.REDEVELOPMENT_PLAN and item.amendment_relationship_status not in {"unverified","unresolved"}),None)
    if document is None: raise PropertyQAError("The controlling Redevelopment Plan could not be resolved.")
    return load_official_document_in_memory(document)


def answer_property_question(
    *,
    question: str,
    address: str | None = None,
    property_record: PropertyRecord | None = None,
    zoning_record: ZoningRecord | None = None,
    property_context_id: str | None = None,
    zoning_context: dict[str, Any] | None = None,
    conversation_id: str | None = None,
    resolution_mode: PropertyQuestionResolutionMode = PropertyQuestionResolutionMode.PROVIDED_CONTEXT,
    top_k_per_topic: int = 4,
    acquisition_mode: DocumentAcquisitionMode = DocumentAcquisitionMode.AUTO,
) -> UnifiedPropertyQuestionResponse:
    resolution_mode = PropertyQuestionResolutionMode(resolution_mode)
    request = UnifiedPropertyQuestionRequest(
        address=address or (property_record.normalized_address if property_record else None),
        property_context_id=property_context_id,
        question=question,
        conversation_id=conversation_id,
        resolution_mode=resolution_mode,
        acquisition_mode=acquisition_mode,
    )
    cleaned_question = _validate_question(request.question)
    if property_record is None or zoning_record is None:
        if zoning_context is not None:
            property_record, zoning_record = property_context_from_demo_result(zoning_context, address=request.address)
        elif request.address and request.resolution_mode == PropertyQuestionResolutionMode.TEST_FIXTURE:
            property_record, zoning_record = property_context_from_known_fixture(request.address)
        else:
            raise PropertyQAError(
                "A verified property context is required. Deterministic fixtures are available only in explicit test_fixture mode."
            )

    resolution = resolve_applicable_documents(property_record=property_record, zoning_record=zoning_record)
    document_scope = scope_from_resolution(
        resolution, property_identifier=property_context_id
    )
    if not document_scope.applicable_document_ids:
        raise PropertyQAError(
            "No verified applicable regulatory documents were resolved for this property."
        )
    resolved_text_documents = [
        document
        for document in resolution.applicable_documents
        if document.document_type is not DocumentType.OFFICIAL_MAP
    ]
    applicable_document_ids = list(document_scope.applicable_document_ids)
    applicable_documents = [document for document in resolved_text_documents if document.amendment_relationship_status not in {"unverified", "unresolved"}]
    excluded_documents = _excluded_documents(resolution.applicable_documents)
    zone_rule_set = None
    controlling_rdp = next(
        (
            document
            for document in applicable_documents
            if document.document_type is DocumentType.REDEVELOPMENT_PLAN
        ),
        None,
    )
    if controlling_rdp and zoning_record.subdistrict:
        try:
            zone_rule_set = build_zone_rule_set(
                retrieve_zone_regulation_bundle(
                    document=controlling_rdp,
                    zone_name=zoning_record.subdistrict,
                )
            )
        except ZoneBundleRetrievalError:
            zone_rule_set = None
    topics = _decompose_unified_question(cleaned_question)
    if zoning_record.redevelopment_plan:
        topics = _decompose_rdp_question(cleaned_question, zoning_record)
    registry = load_registry()

    topic_results: list[UnifiedTopicResult] = []
    evidence: list[dict[str, Any]] = []
    rdp_rules: list[RdpDevelopmentRule] = []
    notes: list[str] = [
        "This is a preliminary zoning analysis.",
        "Final compliance depends on lot dimensions, building layout, proposed use, and municipal review.",
    ]
    blocking: list[str] = []
    acquisitions: dict[str, DocumentAcquisitionRecord] = {}
    memory_chunks: dict[str, list[Any]] = {}

    if zoning_record.redevelopment_plan is None and zoning_record.base_zone:
        base_answer = answer_base_zoning_question(
            base_zone=zoning_record.base_zone,
            question=cleaned_question,
            address=property_record.normalized_address,
            historic_district=zoning_record.historic_district,
            overlays=zoning_record.overlay_zones,
            top_k_per_topic=top_k_per_topic,
        )
        for bundle in base_answer.topic_bundles:
            if not _base_bundle_matches(bundle.topic.value, topics):
                continue
            evidence.extend(_tag_evidence(bundle.evidence, document_priority=1))
            result_notes = list(bundle.blocking_diagnostics)
            if bundle.valid_as_of is None and bundle.audit_as_of:
                result_notes.append("Currency is unresolved for this topic; valid_as_of is null.")
            if result_notes:
                blocking.extend(result_notes)
            topic_results.append(
                UnifiedTopicResult(
                    topic=bundle.topic.value,
                    answer_status=_topic_status(bundle.readiness, bundle.answer_status),
                    answer=bundle.answer or "Evidence-backed topic bundle available.",
                    document_ids=bundle.document_ids,
                    section_ids=bundle.section_ids,
                    source_indexes=bundle.source_indexes,
                    important_notes=result_notes,
                    valid_as_of=bundle.valid_as_of,
                    audit_as_of=bundle.audit_as_of,
                )
            )
    else:
        for topic in topics:
            extracted_topic_rules: list[RdpDevelopmentRule] = []
            query = QUESTION_QUERIES.get(topic, QUESTION_QUERIES["general"])
            topic_evidence = _retrieve_unified_evidence(
                query=query,
                applicable_documents=applicable_documents,
                zoning_record=zoning_record,
                top_k=top_k_per_topic,
                acquisition_mode=request.acquisition_mode,
                acquisitions=acquisitions,
                memory_chunks=memory_chunks,
            )
            if zoning_record.redevelopment_plan:
                topic_evidence = _filter_rdp_topic_evidence(topic, topic_evidence)[:top_k_per_topic]
                topic_evidence = [dict(item, _retrieval_topic=topic) for item in topic_evidence]
                extraction = extract_rdp_rules(topic=topic, evidence=topic_evidence, internal_zone=zoning_record.subdistrict)
                rdp_rules.extend(extraction.rules)
                extracted_topic_rules = extraction.rules
            evidence.extend(topic_evidence)
            failed_source = any(record.acquisition_method == "unavailable" for record in acquisitions.values())
            supported = bool(extracted_topic_rules) if zoning_record.redevelopment_plan else bool(topic_evidence)
            status = "answered" if supported else ("unresolved" if failed_source and zoning_record.redevelopment_plan else "insufficient_evidence")
            if not supported:
                blocking.append(f"{topic}: no scoped evidence found in applicable documents")
            topic_results.append(
                UnifiedTopicResult(
                    topic=topic,
                    answer_status=status,
                    answer=_compose_topic_sentence(topic, topic_evidence, status),
                    document_ids=sorted({item["document_id"] for item in topic_evidence}),
                    section_ids=sorted({str(item.get("section_id")) for item in topic_evidence if item.get("section_id")}),
                    source_indexes=list(range(len(topic_evidence))),
                    important_notes=[] if topic_evidence else ["Insufficient scoped evidence for this topic."],
                )
            )

    classified_for_request = classify_question_topics(cleaned_question)
    if zone_rule_set is not None:
        selected_zone_findings = [
            finding
            for finding in zone_rule_set.findings
            if finding.topic in classified_for_request
            or (
                PropertyQuestionTopic.MAX_STORIES in classified_for_request
                and finding.topic is PropertyQuestionTopic.MAX_HEIGHT
            )
        ]
        for finding in selected_zone_findings:
            for citation in finding.citations:
                evidence.append(
                    {
                        "chunk_id": citation.source_id,
                        "document_id": citation.document_id,
                        "section_id": citation.section_identifier,
                        "section": finding.controlling_section,
                        "section_path": citation.section_path,
                        "page": citation.pdf_page_number,
                        "page_start": citation.pdf_page_number,
                        "page_number": citation.pdf_page_number,
                        "source_url": citation.official_url,
                        "text": citation.excerpt,
                        "_retrieval_topic": finding.topic.value,
                    }
                )
        if selected_zone_findings and len(classified_for_request) < len(PropertyQuestionTopic):
            for result in topic_results:
                if result.answer_status in {"insufficient_evidence", "unresolved"}:
                    result.answer_status = "answered"
                    result.important_notes = [
                        note
                        for note in result.important_notes
                        if "Insufficient scoped evidence" not in note
                    ]
    try:
        retrieval_validation = validate_retrieved_chunks(
            evidence, allowed_document_ids=document_scope.allowed_document_ids
        )
    except RetrievalScopeViolation as exc:
        raise PropertyQAError(f"Scoped retrieval failed closed: {exc}") from exc
    sources = _build_sources(evidence, applicable_documents=applicable_documents, registry=registry)
    evidence_document_ids = sorted({source.document_id for source in sources})
    claims = _build_answer_claims(
        property_record=property_record,
        zoning_record=zoning_record,
        topic_results=topic_results,
        sources=sources,
        evidence=evidence,
        rdp_rules=rdp_rules,
    )
    sources, claims = _claim_driven_sources(sources, claims)
    claimed_topics = {claim.topic for claim in claims}
    for topic_result in topic_results:
        if (
            topic_result.answer_status in {"answered", "ready"}
            and topic_result.topic not in claimed_topics
        ):
            topic_result.answer_status = "insufficient_evidence"
            topic_result.answer = (
                f"The {topic_result.topic.replace('_', ' ')} rule was not confirmed "
                "by a final source-backed finding."
            )
            topic_result.important_notes = list(
                dict.fromkeys(
                    [
                        *topic_result.important_notes,
                        "No final claim/source pair passed semantic support validation.",
                    ]
                )
            )
    try:
        validate_answer_evidence(
            sources=sources,
            claims=claims,
            retrieved_chunks=evidence,
            allowed_document_ids=document_scope.allowed_document_ids,
        )
    except RetrievalScopeViolation as exc:
        raise PropertyQAError(f"Final evidence validation failed closed: {exc}") from exc
    relevant_excerpts = _build_relevant_excerpts(sources, evidence)
    answer_status = _overall_status(topic_results)
    notes.extend(_status_notes(topic_results))
    notes.extend(document.user_facing_note for document in excluded_documents)
    notes.extend(resolution.unresolved_contexts)
    notes.extend(sorted(set(blocking)))
    answer_text = compose_unified_property_answer(
        claims=claims,
        topic_results=topic_results,
        status=answer_status,
        zoning_record=zoning_record,
    )
    if zone_rule_set is not None:
        zone_answer = compose_zone_rule_answer(
            zone_rule_set,
            requested_topics=classify_question_topics(cleaned_question),
            lot_area_sqft=property_record.lot_area_sqft,
        )
        if zone_answer:
            markers = [
                f"[{number}]"
                for claim in claims
                for number in claim.citation_numbers
                if f"[{number}]" not in zone_answer
            ]
            answer_text = zone_answer + ("".join(dict.fromkeys(markers)) if markers else "")
    classified_topics = classify_question_topics(cleaned_question)
    if len(classified_topics) <= 3 and any(
        topic in classified_topics
        for topic in (PropertyQuestionTopic.OVERLAY, PropertyQuestionTopic.HISTORIC)
    ):
        parts: list[str] = []
        for key, label, value in (
            ("overlay", "Overlay restrictions", zoning_record.overlay_zones),
            (
                "historic",
                "Historic-district restrictions",
                [zoning_record.historic_district] if zoning_record.historic_district else [],
            ),
        ):
            state = zoning_record.spatial_query_status.get(key, "unresolved")
            if value:
                state = "intersected"
            if state in {"intersection", "intersected"}:
                parts.append(
                    f"{label}: detected — {', '.join(value)}; possible review under "
                    "the applicable district regulations is required."
                )
            elif state == "not_detected":
                parts.append(
                    f"{label}: not detected in the successfully queried official layers."
                )
            elif state == "query_failed":
                parts.append(
                    f"{label}: unresolved because the applicable official layer query failed "
                    "or returned an invalid response."
                )
            else:
                parts.append(f"{label}: not evaluated.")
        answer_text = " ".join(parts)
    if any(result.topic == "variance_or_deviation" for result in topic_results):
        answer_text = (
            "A variance or plan deviation cannot be determined conclusively without "
            "the proposed use, height, setbacks, parking, and other project details. "
            "A proposal that complies with the verified by-right standards does not "
            "require relief from those standards.\n\n"
            + answer_text
        )
    request_id = _stable_id("request", property_record.normalized_address, cleaned_question)
    context_id = property_context_id or _stable_id(
        "context",
        property_record.normalized_address,
        zoning_record.model_dump_json(),
    )
    audit = UnifiedAuditMetadata(
        request_id=request_id,
        property_context_id=context_id,
        verified_at=None,
        valid_as_of=_combined_valid_as_of(topic_results),
        audit_as_of=_combined_audit_as_of(topic_results),
        applicable_document_ids=applicable_document_ids,
        evidence_document_ids=evidence_document_ids,
        excluded_document_ids=[document.document_id for document in excluded_documents],
        retrieval_topic_count=len(topic_results),
        evidence_count=len(evidence),
        blocking_diagnostics=sorted(set(blocking)),
        document_acquisitions=list(acquisitions.values()),
        claim_diagnostics={
            "candidate_chunks": len(evidence),
            "rules_extracted": len(rdp_rules),
            "claims_accepted": len(claims),
            "retrieval_filter": document_scope.retrieval_filter,
            "retrieved_document_ids": retrieval_validation.retrieved_document_ids,
            "rejected_document_ids": retrieval_validation.rejected_document_ids,
            "evidence_validation_result": "valid",
        },
    )
    return UnifiedPropertyQuestionResponse(
        address=request.address or property_record.normalized_address,
        normalized_address=property_record.normalized_address,
        property_context_summary=_context_summary(zoning_record),
        question=cleaned_question,
        answer=answer_text,
        answer_status=answer_status,
        answer_claims=claims,
        supporting_sources=sources,
        relevant_excerpts=relevant_excerpts,
        rdp_development_rules=rdp_rules,
        zone_rule_findings=(zone_rule_set.findings if zone_rule_set else []),
        important_notes=_dedupe(notes),
        topic_results=topic_results,
        applicable_documents=[
            document.model_dump(mode="json", exclude={"local_path"})
            for document in resolution.applicable_documents
        ],
        evidence_document_ids=evidence_document_ids,
        excluded_documents=excluded_documents,
        audit_metadata=audit,
    )


def property_context_from_demo_result(
    result: dict[str, Any],
    *,
    address: str | None = None,
) -> tuple[PropertyRecord, ZoningRecord]:
    location = result.get("location", {})
    base = result.get("base_zoning", {})
    plan = result.get("redevelopment_plan", {})
    property_record = PropertyRecord(
        normalized_address=str(location.get("matched_address") or address or location.get("input_address") or "Unknown address"),
        latitude=_optional_float(location.get("latitude")),
        longitude=_optional_float(location.get("longitude")),
        source_name="streamlit_verified_zoning_context",
    )
    zoning_record = ZoningRecord(
        base_zone=base.get("zone"),
        redevelopment_plan=plan.get("plan"),
        subdistrict=plan.get("internal_zone"),
        overlay_zones=list(result.get("overlays") or []),
        historic_district=result.get("historic_district"),
        warnings=list(result.get("warnings") or []),
        source_names=["streamlit_live_gis_context"],
        spatial_query_status=_spatial_query_status(result),
    )
    return property_record, zoning_record


def _spatial_query_status(result: dict[str, Any]) -> dict[str, str]:
    statuses: dict[str, list[bool]] = {"historic": [], "overlay": []}
    failed = {"historic": False, "overlay": False}
    for row in result.get("layer_matches") or []:
        name = str(row.get("Layer") or "").casefold()
        key = "historic" if "historic" in name else "overlay" if "overlay" in name else None
        if key:
            statuses[key].append(bool(row.get("Matched")))
    for warning in result.get("warnings") or []:
        lower = str(warning).casefold()
        if "historic" in lower:
            failed["historic"] = True
        if "overlay" in lower:
            failed["overlay"] = True
    output: dict[str, str] = {}
    for key, matches in statuses.items():
        if failed[key]:
            output[key] = "query_failed"
        elif matches:
            output[key] = "intersection" if any(matches) else "not_detected"
        else:
            output[key] = "unresolved"
    base = result.get("base_zoning") or {}
    plan = result.get("redevelopment_plan") or {}
    output["base_zoning"] = (
        "resolved"
        if base.get("zone")
        else str(base.get("query_status") or "no_intersection")
    )
    if plan.get("plan"):
        output["redevelopment_plan"] = "resolved"
    elif "redevelopment_plan" in result:
        output["redevelopment_plan"] = str(
            plan.get("query_status") or "not_detected"
        )
    else:
        output["redevelopment_plan"] = "unresolved"
    return output


def property_context_from_known_fixture(address: str) -> tuple[PropertyRecord, ZoningRecord]:
    normalized = normalize_lookup_key(address)
    for fixture in _load_phase14_fixtures():
        if normalize_lookup_key(fixture["input_address"]) == normalized:
            return (
                PropertyRecord(
                    normalized_address=fixture.get("normalized_address") or fixture["input_address"],
                    latitude=fixture.get("latitude"),
                    longitude=fixture.get("longitude"),
                    source_name="phase14_deterministic_fixture",
                ),
                ZoningRecord(
                    base_zone=fixture.get("base_zone"),
                    redevelopment_plan=None,
                    subdistrict=None,
                    overlay_zones=[],
                    historic_district=fixture.get("historic_district"),
                    source_names=["phase14_deterministic_fixture"],
                    spatial_query_status={
                        "base_zoning": "resolved",
                        "redevelopment_plan": "not_detected",
                        "historic": (
                            "resolved" if fixture.get("historic_district") else "not_detected"
                        ),
                        "overlay": "not_detected",
                    },
                ),
            )
    for fixture in _load_zoning_cases():
        if normalize_lookup_key(fixture["address"]) == normalized:
            return (
                PropertyRecord(normalized_address=fixture["address"], source_name="deterministic_zoning_case"),
                ZoningRecord(
                    base_zone=fixture.get("expected_base_zone"),
                    redevelopment_plan=fixture.get("expected_redevelopment_plan"),
                    subdistrict=fixture.get("expected_subdistrict"),
                    overlay_zones=list(fixture.get("expected_overlay_zones") or []),
                    historic_district=fixture.get("expected_historic_district"),
                    source_names=["deterministic_zoning_case"],
                    spatial_query_status={
                        "base_zoning": (
                            "resolved" if fixture.get("expected_base_zone") else "not_separately_mapped"
                        ),
                        "redevelopment_plan": (
                            "resolved"
                            if fixture.get("expected_redevelopment_plan")
                            else "not_detected"
                        ),
                        "historic": (
                            "resolved"
                            if fixture.get("expected_historic_district")
                            else "not_detected"
                        ),
                        "overlay": (
                            "resolved"
                            if fixture.get("expected_overlay_zones")
                            else "not_detected"
                        ),
                    },
                ),
            )
    raise PropertyQAError("Address is not available as a deterministic property context fixture.")


def property_question_endpoint(payload: dict[str, Any]) -> dict[str, Any]:
    """Repository-local equivalent of POST /api/property/question."""
    request = UnifiedPropertyQuestionRequest.model_validate(payload)
    return answer_property_question(
        address=request.address,
        property_context_id=request.property_context_id,
        question=request.question,
        conversation_id=request.conversation_id,
        resolution_mode=request.resolution_mode,
        acquisition_mode=request.acquisition_mode,
    ).model_dump(mode="json")


def _validate_question(question: str) -> str:
    cleaned = re.sub(r"\s+", " ", question).strip()
    if not cleaned:
        raise ValueError("question cannot be blank.")
    if len(cleaned) > 1000:
        raise ValueError("question is too long.")
    if "\x00" in cleaned:
        raise ValueError("question contains unsupported characters.")
    return cleaned


def _decompose_unified_question(question: str) -> list[str]:
    mapped: list[str] = []
    lower = question.casefold()
    story_only = bool(re.search(r"\bstor(?:y|ies)\b|\bfloors?\b", lower)) and not any(
        value in lower for value in ("height", "tall")
    )
    for topic in classify_question_topics(question):
        legacy = {
            PropertyQuestionTopic.PERMITTED_USES: "permitted_uses",
            PropertyQuestionTopic.ACCESSORY_USES: "accessory_structures",
            PropertyQuestionTopic.PROHIBITED_USES: "permitted_uses",
            PropertyQuestionTopic.MAX_STORIES: "stories",
            PropertyQuestionTopic.MAX_HEIGHT: "height",
            PropertyQuestionTopic.MIN_HEIGHT: "height",
            PropertyQuestionTopic.LOT_COVERAGE: "lot_coverage",
            PropertyQuestionTopic.FRONT_SETBACK: "setbacks",
            PropertyQuestionTopic.REAR_SETBACK: "setbacks",
            PropertyQuestionTopic.SIDE_SETBACK: "setbacks",
            PropertyQuestionTopic.BUILDING_STEPBACK: "setbacks",
            PropertyQuestionTopic.MIN_LOT_AREA: "lot_dimensions",
            PropertyQuestionTopic.MIN_LOT_WIDTH: "lot_dimensions",
            PropertyQuestionTopic.MIN_LOT_DEPTH: "lot_dimensions",
            PropertyQuestionTopic.DENSITY: "density",
            PropertyQuestionTopic.FAR: "density",
            PropertyQuestionTopic.PARKING: "parking",
            PropertyQuestionTopic.BICYCLE_PARKING: "parking",
            PropertyQuestionTopic.ACCESS_RESTRICTIONS: "parking",
            PropertyQuestionTopic.OVERLAY: "overlay",
            PropertyQuestionTopic.HISTORIC: "historic",
            PropertyQuestionTopic.VARIANCE: "variance",
            PropertyQuestionTopic.DEVIATION: "variance",
            PropertyQuestionTopic.SITE_PLAN_REVIEW: "procedures",
            PropertyQuestionTopic.ZONING_PERMIT: "procedures",
            PropertyQuestionTopic.GENERAL_FEASIBILITY: "general",
        }.get(topic)
        if story_only and legacy == "height":
            continue
        if legacy:
            mapped.append(legacy)
    return _dedupe(mapped) or ["general"]


def decompose_rdp_question(question: str, zoning_record: ZoningRecord) -> list[str]:
    lower=question.casefold()
    classified = classify_question_topics(question)
    if len(classified) == len(PropertyQuestionTopic):
        topics=list(RDP_DEVELOPMENT_TOPICS)
    else:
        topics=[]
        if "prohibit" in lower: topics.append("prohibited_uses")
        elif "conditional" in lower: topics.append("conditional_uses")
        elif "use" in lower or "residential" in lower or "commercial" in lower: topics.append("principal_permitted_uses")
        if "height" in lower or "how tall" in lower: topics.append("maximum_building_height")
        if re.search(r"\bstor(?:y|ies)\b|\bfloors?\b",lower): topics.append("maximum_stories")
        if "setback" in lower or "yard" in lower:
            if "front" in lower: topics.append("minimum_front_yard")
            if "side" in lower: topics.append("minimum_side_yard")
            if "rear" in lower: topics.append("minimum_rear_yard")
            if not any(value in lower for value in ("front","side","rear")): topics.extend(("minimum_front_yard","minimum_side_yard","minimum_rear_yard"))
        if "building coverage" in lower: topics.append("maximum_building_coverage")
        if "lot coverage" in lower: topics.append("maximum_lot_coverage")
        if "coverage" in lower and not any(value in lower for value in ("building coverage","lot coverage")): topics.extend(("maximum_building_coverage","maximum_lot_coverage"))
        if "floor area ratio" in lower or re.search(r"\bfar\b",lower): topics.append("floor_area_ratio")
        if "density" in lower or "units per acre" in lower: topics.append("residential_density")
        if "lot area" in lower or "lot size" in lower: topics.append("minimum_lot_area")
        if "lot width" in lower: topics.append("minimum_lot_width")
        if "parking" in lower: topics.append("parking")
        if "loading" in lower: topics.append("loading")
        if "accessory use" in lower: topics.append("accessory_uses")
        if any(value in lower for value in ("accessory structure","garage","shed","fence")): topics.append("accessory_structures")
        if "site plan" in lower: topics.append("site_plan_review")
        if "planning board" in lower: topics.append("planning_board_review")
        if any(value in lower for value in ("variance","deviation","waiver","hardship")): topics.append("variance_or_deviation")
    if zoning_record.historic_district and (not topics or "historic" in lower): topics.append("historic_requirements")
    if zoning_record.overlay_zones and (not topics or "overlay" in lower): topics.append("overlay_requirements")
    return _dedupe(topics) or ["general"]


_decompose_rdp_question = decompose_rdp_question


def _retrieve_unified_evidence(
    *,
    query: str,
    applicable_documents: list[ApplicableDocument],
    zoning_record: ZoningRecord,
    top_k: int,
    acquisition_mode: DocumentAcquisitionMode = DocumentAcquisitionMode.AUTO,
    acquisitions: dict[str, DocumentAcquisitionRecord] | None = None,
    memory_chunks: dict[str, list[Any]] | None = None,
) -> list[dict[str, Any]]:
    acquisitions = acquisitions if acquisitions is not None else {}
    memory_chunks = memory_chunks if memory_chunks is not None else {}
    evidence: list[dict[str, Any]] = []
    for document in applicable_documents:
        retrieval_zone = _retrieval_zone_name(document, zoning_record.subdistrict)
        allowed_sections = _topic_scope_for_document(
            document=document,
            query=query,
            zoning_record=zoning_record,
        )
        if document.document_id == "jersey_city_ldo" and zoning_record.base_zone:
            from src.base_zoning_pipeline import build_topic_request
            # Use a broad general scope for supplemental/base LDO only when the base zone is the active context.
            allowed_sections = build_topic_request(
                district=zoning_record.base_zone,
                topic=_base_topic_for_query(query),
            ).allowed_section_ids
        if document.document_id == "jersey_city_ldo" and zoning_record.redevelopment_plan:
            continue
        use_local = document.text_retrieval_available and acquisition_mode is not DocumentAcquisitionMode.REMOTE_MEMORY
        if acquisition_mode is DocumentAcquisitionMode.LOCAL_INDEX and not use_local:
            acquisitions[document.document_id] = DocumentAcquisitionRecord(document_id=document.document_id,document_title=document.title,acquisition_method="unavailable",content_loaded=False,source_format=document.source_format,source_url=document.source_url,error="Verified local index is unavailable.")
            continue
        if use_local:
            results = search_chunks(query=query,allowed_document_ids=[document.document_id],allowed_section_ids=allowed_sections,zone_name=retrieval_zone,top_k=top_k)
            acquisitions.setdefault(document.document_id,DocumentAcquisitionRecord(document_id=document.document_id,document_title=document.title,acquisition_method="local_index",content_loaded=True,persisted_to_disk=True,source_format=document.source_format,source_url=document.source_url))
        elif document.source_url:
            try:
                if document.document_id not in memory_chunks:
                    content=load_official_document_in_memory(document); memory_chunks[document.document_id]=chunk_in_memory_document(content)
                    acquisitions[document.document_id]=DocumentAcquisitionRecord(document_id=document.document_id,document_title=document.title,acquisition_method="remote_memory_pdf" if content.source_format=="application/pdf" else "remote_memory_html",content_loaded=True,persisted_to_disk=False,source_format=content.source_format,source_url=content.source_url,content_hash=content.content_hash,loaded_at=content.loaded_at,page_or_section_count=len(content.pages_or_sections),chunk_count=len(memory_chunks[document.document_id]))
                results=search_in_memory_chunks(query,memory_chunks[document.document_id],allowed_document_ids=[document.document_id],allowed_section_ids=allowed_sections,zone_name=retrieval_zone,top_k=top_k)
            except OfficialDocumentFetchError as exc:
                acquisitions[document.document_id]=DocumentAcquisitionRecord(document_id=document.document_id,document_title=document.title,acquisition_method="unavailable",content_loaded=False,persisted_to_disk=False,source_format=document.source_format,source_url=document.source_url,error=str(exc))
                continue
        else:
            acquisitions[document.document_id]=DocumentAcquisitionRecord(document_id=document.document_id,document_title=document.title,acquisition_method="unavailable",content_loaded=False,error="No registered official source URL is available.")
            continue
        for result in results:
            section_id = result.get("section_id")
            if allowed_sections and section_id not in allowed_sections:
                continue
            result["_document_priority"] = document.priority
            evidence.append(result)
    return evidence


def _retrieval_zone_name(
    document: ApplicableDocument,
    resolved_subdistrict: str | None,
) -> str | None:
    """Use a numbered plan heading when GIS returns only its descriptive alias."""
    if not resolved_subdistrict or not document.applicable_sections:
        return resolved_subdistrict
    normalized = normalize_lookup_key(resolved_subdistrict)
    exact = next(
        (
            section
            for section in document.applicable_sections
            if normalize_lookup_key(section) == normalized
        ),
        None,
    )
    if exact:
        return exact
    descriptive_matches = [
        section
        for section in document.applicable_sections
        if normalized and normalized in normalize_lookup_key(section)
    ]
    return descriptive_matches[0] if len(descriptive_matches) == 1 else resolved_subdistrict


def _base_topic_for_query(query: str):
    from src.schemas.base_zoning import BaseZoningTopic

    lower = query.casefold()
    if "parking" in lower:
        return BaseZoningTopic.PARKING
    if "height" in lower:
        return BaseZoningTopic.BUILDING_HEIGHT
    if "stories" in lower:
        return BaseZoningTopic.MAXIMUM_STORIES
    if "coverage" in lower:
        return BaseZoningTopic.BUILDING_COVERAGE
    if "setback" in lower:
        return BaseZoningTopic.SETBACKS
    if "accessory" in lower:
        return BaseZoningTopic.ACCESSORY_STRUCTURES
    if "variance" in lower or "waiver" in lower:
        return BaseZoningTopic.VARIANCE
    return BaseZoningTopic.PRINCIPAL_PERMITTED_USES


def _topic_scope_for_document(
    *,
    document: ApplicableDocument,
    query: str,
    zoning_record: ZoningRecord,
) -> list[str] | None:
    if document.document_id == "jersey_city_ldo" and zoning_record.base_zone:
        from src.base_zoning_pipeline import build_topic_request

        return build_topic_request(
            district=zoning_record.base_zone,
            topic=_base_topic_for_query(query),
        ).allowed_section_ids
    if document.document_id == "jersey_city_ldo" and zoning_record.redevelopment_plan:
        return []
    if zoning_record.subdistrict:
        try:
            scope = resolve_retrieval_scope(
                document_id=document.document_id,
                context_name=zoning_record.subdistrict,
                question_category=_scope_category_for_query(query),
            )
        except RetrievalScopeError:
            return None
        return scope.allowed_section_ids if not scope.scope_fallback_used else None
    return None


def _scope_category_for_query(query: str) -> str:
    lower = query.casefold()
    if "height" in lower:
        return "maximum_height"
    if "stories" in lower:
        return "maximum_stories"
    if "coverage" in lower:
        return "building_coverage"
    if "setback" in lower:
        return "setbacks"
    if "parking" in lower:
        return "parking"
    if "definition" in lower:
        return "definitions"
    return "permitted_uses"


def _filter_rdp_topic_evidence(topic: str, evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    terms = {
        "principal_permitted_uses": ("permitted", "principal use", "allowed use", "use"),
        "prohibited_uses": ("prohibited", "prohibited use"),
        "conditional_uses": ("conditional use", "special use"),
        "maximum_building_height": ("maximum", "height", "feet"),
        "maximum_stories": ("maximum", "stories", "story"),
        "minimum_front_yard": ("front yard", "setback", "sidewalk width"),
        "minimum_side_yard": ("side yard", "setback"),
        "minimum_rear_yard": ("rear yard", "stepback", "setback"),
        "maximum_building_coverage": ("building coverage", "building envelope"),
        "maximum_lot_coverage": ("lot coverage", "cover 100%"),
        "floor_area_ratio": ("floor area ratio", "far"),
        "residential_density": ("density", "units per acre"),
        "minimum_lot_area": ("minimum lot area", "lot size"),
        "minimum_lot_width": ("minimum lot width",),
        "parking": ("parking", "loading", "off-street"),
        "loading": ("loading",),
        "accessory_uses": ("accessory use",),
        "accessory_structures": ("accessory", "secondary"),
        "site_plan_review": ("site plan", "application", "approval"),
        "planning_board_review": ("planning board", "approval"),
        "variance_or_deviation": ("variance", "deviation", "hardship", "planning board"),
        "historic_requirements": ("historic", "preservation"),
        "overlay_requirements": ("overlay",),
    }.get(topic, ())
    accepted=[]
    numeric_topic=topic in {"maximum_building_height","maximum_stories","minimum_front_yard","minimum_rear_yard","maximum_building_coverage","maximum_lot_coverage","minimum_lot_area","minimum_lot_width"}
    for item in evidence:
        text=" ".join(str(item.get("text") or "").split()); lower=text.casefold()
        heading=" ".join(str(item.get(key) or "") for key in ("section","section_title","section_path")).casefold()
        if not item.get("chunk_id") or not text: continue
        if "table of contents" in lower or lower.startswith("contents "): continue
        if topic not in {"variance_or_deviation","site_plan_review","planning_board_review"} and any(word in heading for word in ("variance","deviation","hardship")): continue
        if topic not in {"historic_requirements","overlay_requirements"} and "affordable housing" in heading: continue
        heading_rules={
            "principal_permitted_uses":("permitted","zone "), "prohibited_uses":("prohibited","zone "),
            "conditional_uses":("conditional","zone "),
            "maximum_building_height":("height","density","bulk","zone "), "maximum_stories":("height","density","bulk","zone "),
            "minimum_front_yard":("height","density","yard","zone "), "minimum_side_yard":("height","density","yard","zone "), "minimum_rear_yard":("height","density","yard","zone "),
            "maximum_building_coverage":("coverage","density","bulk","zone "), "maximum_lot_coverage":("coverage","density","bulk","zone "),
            "floor_area_ratio":("height","density","bulk","zone "), "residential_density":("height","density","bulk","zone "),
            "minimum_lot_area":("lot size","dimension","zone "), "minimum_lot_width":("lot size","dimension","zone "),
            "parking":("parking","loading","general","zone "),
            "loading":("parking","loading","general","zone "), "accessory_uses":("accessory","zone "),
            "accessory_structures":("accessory","zone "),
            "site_plan_review":("approval","planning","general","jackson hill"), "planning_board_review":("approval","planning","general","jackson hill"), "variance_or_deviation":("deviation","planning","general","jackson hill"),
        }.get(topic,())
        if heading and heading_rules and not any(value in heading for value in heading_rules): continue
        if topic == "principal_permitted_uses" and any(value in heading for value in ("prohibited","accessory")): continue
        score=sum(2 if term in heading else 1 if term in lower else 0 for term in terms)
        if numeric_topic and not re.search(r"\d",text): continue
        if score < (2 if numeric_topic else 1): continue
        copied=dict(item); copied["_topic_relevance_score"]=score; accepted.append(copied)
    accepted.sort(key=lambda item:(-int(item["_topic_relevance_score"]),int(item.get("page_start",item.get("page",9999)) or 9999)))
    return accepted


def _base_bundle_matches(bundle_topic: str, requested_topics: list[str]) -> bool:
    if "development_potential" in requested_topics:
        return True
    aliases = {
        "height": {"building_height"},
        "stories": {"maximum_stories"},
        "lot_coverage": {"building_coverage"},
        "permitted_uses": {"principal_permitted_uses"},
        "procedures": {"procedures", "zoning_permit", "site_plan_review", "conditional_use_approval"},
        "nonconforming": {"nonconforming", "nonconforming_use", "nonconforming_structure", "nonconforming_lot"},
        "historic": {"historic_requirements"},
        "overlay": {"overlay_requirements"},
    }
    expanded = set(requested_topics)
    for topic in requested_topics:
        expanded.update(aliases.get(topic, set()))
    return bundle_topic in expanded


def _build_sources(
    evidence: list[dict[str, Any]],
    *,
    applicable_documents: list[ApplicableDocument],
    registry: dict[str, Any],
) -> list[UnifiedSupportingSource]:
    documents = {document.document_id: document for document in applicable_documents}
    sources: list[UnifiedSupportingSource] = []
    seen: set[tuple[str, str | None, int | None, str | None]] = set()
    for item in evidence:
        document_id = str(item.get("document_id"))
        document = documents.get(document_id)
        if document is None:
            continue
        section_id = item.get("section_id")
        page = item.get("page_start", item.get("page", item.get("page_number")))
        page_number = int(page) if isinstance(page, int) or (isinstance(page, str) and page.isdigit()) else None
        anchor = item.get("source_anchor") or section_id
        key = (document_id, str(section_id) if section_id else None, page_number, str(anchor) if anchor else None)
        if key in seen:
            continue
        seen.add(key)
        registry_doc = registry["documents"].get(document_id, {})
        source_url = item.get("source_url") or item.get("source_page_url") or document.source_url or registry_doc.get("document_url")
        section_title = _clean_section_title(item.get("section") or item.get("section_title"))
        section_label = _clean_section_label(item.get("section_number") or _short_section_label(str(section_id) if section_id else None))
        locator = _display_locator(document, section_label=section_label, section_title=section_title, page_number=page_number)
        sources.append(
            UnifiedSupportingSource(
                citation_number=len(sources) + 1,
                document_id=document_id,
                document_title=document.title,
                document_type=document.document_type.value,
                source_role_label=_source_role_label(item, document),
                section_id=str(section_id) if section_id else None,
                section_label=section_label,
                section_title=str(section_title) if section_title else None,
                page_number=None if document.document_type in {DocumentType.BASE_ZONING_ORDINANCE, DocumentType.HISTORIC_DISTRICT_REGULATION, DocumentType.OVERLAY_REGULATION} else page_number,
                file_page_index=None if page_number is None else page_number - 1,
                source_anchor=str(anchor) if anchor else None,
                display_locator=locator,
                official_source_url=source_url,
                source_url=source_url,
                source_indexes=[str(item.get("chunk_id"))] if item.get("chunk_id") else [],
            )
        )
    return sources


def _display_locator(
    document: ApplicableDocument,
    *,
    section_label: str | None,
    section_title: Any,
    page_number: int | None,
) -> str:
    if document.document_type in {DocumentType.REDEVELOPMENT_PLAN, DocumentType.REDEVELOPMENT_PLAN_AMENDMENT}:
        suffix = f", PDF page {page_number}" if page_number else ""
        return f"{document.title}, {section_title or section_label or 'scoped section'}{suffix}"
    title = str(section_title).replace(str(section_label), "").strip(" .-") if section_title and section_label else section_title
    return f"{section_label or 'Official Municode section'}" + (f" — {title}" if title else "")


def _source_role_label(item: dict[str, Any], document: ApplicableDocument) -> str:
    section_id = str(item.get("section_id") or "")
    if document.document_type is DocumentType.REDEVELOPMENT_PLAN:
        return "Controlling redevelopment plan rule"
    if "S345-70" in section_id:
        return "Supplemental parking rule"
    if "S345-59.6" in section_id:
        return "Historic overlay requirement"
    if "S345-71" in section_id:
        return "Historic design standard"
    if "S345-58" in section_id:
        return "H base district rule"
    if "S345-6" in section_id:
        return "Definition"
    if document.document_type is DocumentType.BASE_ZONING_ORDINANCE:
        return "Controlling district rule"
    return document.source_role.replace("_", " ").title()


def _compose_topic_sentence(topic: str, evidence: list[dict[str, Any]], status: str) -> str:
    if status != "answered":
        return f"The {topic.replace('_', ' ')} question could not be answered from scoped applicable evidence."
    return f"Scoped applicable sources contain evidence relevant to {topic.replace('_', ' ')}."


def compose_unified_property_answer(
    *,
    claims: list[AnswerClaim],
    topic_results: list[UnifiedTopicResult],
    status: UnifiedAnswerStatus,
    zoning_record: ZoningRecord,
) -> str:
    if claims:
        lines: list[str] = []
        context = _governing_context_sentence(zoning_record)
        if context:
            lines.append(context)
        for claim in claims:
            citations = "".join(f"[{number}]" for number in claim.citation_numbers)
            lines.append(f"{claim.text}{citations}")
        unresolved = [
            item.topic
            for item in topic_results
            if item.answer_status not in {"answered", "ready", "partial_currency_unresolved"}
        ]
        if unresolved:
            lines.append(
                "I could not fully verify these topics from the currently indexed official text: "
                f"{', '.join(unresolved)}."
            )
        elif status is UnifiedAnswerStatus.PARTIALLY_ANSWERED:
            lines.append("This answer remains subject to the currency/currentness diagnostics in the notes.")
        return "\n\n".join(lines)
    if not topic_results:
        return "I could not identify a supported zoning topic for this question."
    if status is UnifiedAnswerStatus.UNRESOLVED and zoning_record.redevelopment_plan:
        return (
            "The applicable Redevelopment Plan was identified, but its official document "
            "content could not be loaded at this time. I therefore could not verify an "
            "answer from the plan text."
        )
    return "The applicable sources were found, but no source-supported answer claims could be composed for this question."


def _build_answer_claims(
    *,
    property_record: PropertyRecord,
    zoning_record: ZoningRecord,
    topic_results: list[UnifiedTopicResult],
    sources: list[UnifiedSupportingSource],
    evidence: list[dict[str, Any]],
    rdp_rules: list[RdpDevelopmentRule],
) -> list[AnswerClaim]:
    claims: list[AnswerClaim] = []
    for topic in topic_results:
        if topic.answer_status not in {"answered", "ready", "partial_currency_unresolved"}:
            continue
        topic_sources = _sources_for_topic(topic, sources, evidence)
        if not topic_sources:
            continue
        matching_rules=[rule for rule in rdp_rules if rule.topic.value == topic.topic]
        is_rdp=any(source.document_type in {"redevelopment_plan","redevelopment_plan_amendment"} for source in topic_sources)
        if is_rdp:
            rule_indexes={index for rule in matching_rules for index in rule.source_indexes}
            topic_sources=[source for source in topic_sources if rule_indexes.intersection(source.source_indexes)]
            if not matching_rules or not topic_sources: continue
            displayed_indexes={index for source in topic_sources for index in source.source_indexes}
            matching_rules=[rule for rule in matching_rules if displayed_indexes.intersection(rule.source_indexes)]
            if not matching_rules: continue
            text=_rdp_rule_claim_text(topic.topic,matching_rules,zoning_record.subdistrict)
        else:
            text = _claim_text_for_topic(property_record=property_record,zoning_record=zoning_record,topic=topic,sources=topic_sources)
        if not text:
            continue
        excerpt = _supported_excerpt(topic.topic, evidence, topic.section_ids, topic.document_ids)
        if excerpt and not is_rdp:
            text += f' Relevant controlling text states: "{excerpt}"'
        claims.append(
            AnswerClaim(
                claim_id=f"claim_{len(claims) + 1}",
                topic=topic.topic,
                text=text,
                citation_numbers=[source.citation_number for source in topic_sources],
                source_indexes=[
                    source_index
                    for source in topic_sources
                    for source_index in source.source_indexes
                ],
                status="supported_with_currency_note" if topic.answer_status == "partial_currency_unresolved" else "supported",
                validation_status=("source_supported" if any(source.document_type in {"redevelopment_plan","redevelopment_plan_amendment"} for source in topic_sources) else "verified_structured"),
                claim_generation_method=("structured_rdp_rule" if is_rdp and any(rule.extraction_method != "deterministic_extractive" for rule in matching_rules) else "deterministic_rdp_extractive" if is_rdp else "structured_base_zoning_rule"),
                document_id=topic_sources[0].document_id,
                internal_zone=zoning_record.subdistrict if any(source.document_type == "redevelopment_plan" for source in topic_sources) else None,
            )
        )
    return claims


def _rdp_rule_claim_text(topic: str, rules: list[RdpDevelopmentRule], zone: str | None) -> str:
    values=[]
    for rule in rules[:8]:
        condition=f" ({'; '.join(rule.conditions)})" if rule.conditions else ""
        values.append(f"{rule.value}{condition}")
    scope=f"The applicable {zone or 'redevelopment-plan'} provisions"
    if topic == "principal_permitted_uses": return f"{scope} identify these permitted-use rules: {values[0]}"
    if topic in {"site_plan_review","planning_board_review","variance_or_deviation","other_procedures"}: return f"{scope} state the following qualified procedure; approval is not guaranteed: {values[0]}"
    return f"{scope} state the following {topic.replace('_',' ')} standard(s): " + "; ".join(values) + "."


def _claim_driven_sources(
    sources: list[UnifiedSupportingSource], claims: list[AnswerClaim]
) -> tuple[list[UnifiedSupportingSource], list[AnswerClaim]]:
    """Expose only evidence used by accepted claims and rebuild consecutive citations."""
    used_indexes={index for claim in claims for index in claim.source_indexes}
    selected=[source for source in sources if used_indexes.intersection(source.source_indexes)]
    old_to_new={source.citation_number:index for index,source in enumerate(selected,start=1)}
    selected=[source.model_copy(update={"citation_number":old_to_new[source.citation_number]}) for source in selected]
    rebuilt=[]
    for claim in claims:
        citations=[old_to_new[number] for number in claim.citation_numbers if number in old_to_new]
        if not citations or not claim.source_indexes: continue
        rebuilt.append(claim.model_copy(update={"citation_numbers":list(dict.fromkeys(citations))}))
    return selected, rebuilt


def _supported_excerpt(topic: str, evidence: list[dict[str, Any]], section_ids: list[str], document_ids: list[str]) -> str | None:
    section_set=set(section_ids); document_set=set(document_ids)
    keywords={"height":("maximum","height","feet","stories"),"building_height":("maximum","height","feet","stories"),"stories":("maximum","stories","story","floors"),"maximum_stories":("maximum","stories","story","floors"),"permitted_uses":("permitted","uses"),"principal_permitted_uses":("permitted","uses"),"development_potential":("permitted","height","stories","setback","parking")}.get(topic,())
    if not keywords: return None
    candidates=[]
    for item in evidence:
        if item.get("_retrieval_topic") and item.get("_retrieval_topic") != topic: continue
        if document_set and item.get("document_id") not in document_set: continue
        if section_set and item.get("section_id") not in section_set: continue
        for passage in re.split(r"(?<=[.;])\s+|\n+",str(item.get("text") or "")):
            cleaned=" ".join(passage.split()).strip()
            score=sum(word in cleaned.casefold() for word in keywords)
            if score and 20 <= len(cleaned) <= 600: candidates.append((score,bool(re.search(r"\d",cleaned)),cleaned))
        full=" ".join(str(item.get("text") or "").split())
        positions=[full.casefold().find(word) for word in keywords if word in full.casefold()]
        if positions:
            start=max(0,min(position for position in positions if position >= 0)-40)
            window=full[start:start+350].strip()
            candidates.append((sum(word in window.casefold() for word in keywords),bool(re.search(r"\d",window)),window))
    if not candidates: return None
    candidates.sort(key=lambda row:(-row[1],-row[0],-len(row[2])))
    return candidates[0][2][:350].rstrip()


def _build_relevant_excerpts(sources: list[UnifiedSupportingSource], evidence: list[dict[str, Any]]) -> list[RelevantSourceExcerpt]:
    by_index={str(item.get("chunk_id")):item for item in evidence if item.get("chunk_id")}
    excerpts=[]
    for source in sources:
        for source_index in source.source_indexes:
            item=by_index.get(source_index)
            text=" ".join(str((item or {}).get("text") or "").split())
            if not text: continue
            excerpts.append(RelevantSourceExcerpt(citation_number=source.citation_number,document_title=source.document_title,section_title=source.section_title,page_number=source.page_number,page_label=f"PDF page {source.page_number}" if source.page_number else source.display_locator,excerpt=text[:700].rstrip(),source_index=source_index))
            break
    return excerpts


def _sources_for_topic(
    topic: UnifiedTopicResult,
    sources: list[UnifiedSupportingSource],
    evidence: list[dict[str, Any]],
) -> list[UnifiedSupportingSource]:
    section_ids = set(topic.section_ids)
    topic_indexes={str(item.get("chunk_id")) for item in evidence if item.get("_retrieval_topic") == topic.topic and item.get("chunk_id")}
    matching = [
        source
        for source in sources
        if source.section_id in section_ids
        and (not topic.document_ids or source.document_id in set(topic.document_ids))
        and (not topic_indexes or bool(topic_indexes.intersection(source.source_indexes)))
        and _source_matches_topic(topic.topic, source)
    ]
    limit = 4 if topic.topic == "historic_requirements" else 3
    return matching[:limit]


def _source_matches_topic(topic: str, source: UnifiedSupportingSource) -> bool:
    if source.document_type not in {"redevelopment_plan","redevelopment_plan_amendment"}:
        return True
    heading=(source.section_title or source.section_label or "").casefold()
    rules={
        "principal_permitted_uses":("permitted","zone "), "prohibited_uses":("prohibited","zone "), "conditional_uses":("conditional","zone "),
        "maximum_building_height":("height","density","bulk","zone "), "maximum_stories":("height","density","bulk","zone "),
        "minimum_front_yard":("setback","yard","density","height","zone "), "minimum_side_yard":("setback","yard","density","height","zone "), "minimum_rear_yard":("setback","yard","density","height","zone "),
        "maximum_building_coverage":("coverage","density","bulk","height","zone "), "maximum_lot_coverage":("coverage","density","bulk","height","zone "),
        "floor_area_ratio":("density","height","zone "), "residential_density":("density","height","zone "),
        "minimum_lot_area":("lot size","dimension","zone "), "minimum_lot_width":("lot size","dimension","zone "),
        "parking":("parking","loading","general","zone "), "loading":("parking","loading","general","zone "),
        "accessory_uses":("accessory","zone "), "accessory_structures":("accessory","zone "),
        "site_plan_review":("approval","planning","general","jackson hill"), "planning_board_review":("approval","planning","general","jackson hill"), "variance_or_deviation":("variance","deviation","planning","jackson hill"),
    }.get(topic,())
    return not heading or not rules or any(value in heading for value in rules)


def _claim_text_for_topic(
    *,
    property_record: PropertyRecord,
    zoning_record: ZoningRecord,
    topic: UnifiedTopicResult,
    sources: list[UnifiedSupportingSource],
) -> str:
    locator = _friendly_source_summary(sources)
    if topic.topic in {"principal_permitted_uses", "permitted_uses"}:
        return f"Potential use rules for this property are governed by the scoped use provisions in {locator}."
    if topic.topic == "conditional_uses":
        return f"Conditional-use possibilities, if any, must be checked against the scoped conditional-use provisions in {locator}."
    if topic.topic in {"building_height", "height"}:
        return f"The maximum-building-height question is governed by the scoped height provisions in {locator}."
    if topic.topic in {"maximum_stories", "stories"}:
        caveat = " The indexed rule still has a currency/currentness note." if topic.answer_status == "partial_currency_unresolved" else ""
        return f"The story-limit question is governed by the scoped story provisions in {locator}.{caveat}"
    if topic.topic in {"building_coverage", "lot_coverage"}:
        return f"Building or lot coverage must be checked against the scoped coverage provisions in {locator}."
    if topic.topic == "setbacks":
        return f"Setbacks and yard controls must be checked against the scoped setback provisions in {locator}."
    if topic.topic == "parking":
        return f"Parking and loading requirements may apply under the scoped district and general parking provisions in {locator}."
    if topic.topic == "accessory_structures":
        return f"Accessory structures and related controls are addressed by the scoped accessory provisions in {locator}."
    if topic.topic == "procedures":
        return f"Variance or waiver procedure evidence is available in {locator}; this does not guarantee approval."
    if topic.topic == "variance":
        return f"Variance or waiver requests, if needed, are governed by the scoped procedure provisions in {locator}; approval is discretionary."
    if topic.topic == "historic_requirements":
        district = zoning_record.historic_district or "the resolved historic context"
        return (
            f"The property is flagged for {district}; historic restrictions and possible review must be checked against "
            f"the scoped historic provisions in {locator}. Design or construction conclusions still require project details."
        )
    if topic.topic == "overlay_requirements":
        return f"Overlay restrictions, if applicable, must be checked against the scoped overlay provisions in {locator}."
    if topic.topic == "general":
        return f"The applicable zoning question is supported by scoped evidence in {locator}."
    return ""


def _friendly_source_summary(sources: list[UnifiedSupportingSource]) -> str:
    labels = []
    for source in sources:
        if source.page_number:
            labels.append(f"{source.document_title}, {source.section_title or source.section_label}, PDF page {source.page_number}")
        else:
            labels.append(f"{source.document_title}, {source.display_locator}")
    return "; ".join(labels)


def _governing_context_sentence(zoning_record: ZoningRecord) -> str:
    if zoning_record.redevelopment_plan:
        zone = f", {zoning_record.subdistrict}" if zoning_record.subdistrict else ""
        return f"The governing zoning context resolved to {zoning_record.redevelopment_plan}{zone}."
    if zoning_record.base_zone:
        historic = f" with historic district context ({zoning_record.historic_district})" if zoning_record.historic_district else ""
        return f"The governing zoning context resolved to base zoning district {zoning_record.base_zone}{historic}."
    return ""


def _overall_status(topic_results: list[UnifiedTopicResult]) -> UnifiedAnswerStatus:
    if not topic_results:
        return UnifiedAnswerStatus.UNSUPPORTED_QUESTION
    statuses = {item.answer_status for item in topic_results}
    if statuses <= {"answered", "ready"}:
        return UnifiedAnswerStatus.ANSWERED
    if any(status in statuses for status in {"requires_project_details"}):
        if any(status in statuses for status in {"answered", "ready", "partial_currency_unresolved"}):
            return UnifiedAnswerStatus.PARTIALLY_ANSWERED
        return UnifiedAnswerStatus.REQUIRES_PROJECT_DETAILS
    if any(status in statuses for status in {"blocked_missing_section", "partial_currency_unresolved"}):
        return UnifiedAnswerStatus.PARTIALLY_ANSWERED
    if "insufficient_evidence" in statuses:
        return UnifiedAnswerStatus.PARTIALLY_ANSWERED if statuses.intersection({"answered","ready","partial_currency_unresolved"}) else UnifiedAnswerStatus.INSUFFICIENT_EVIDENCE
    if "unresolved" in statuses:
        return UnifiedAnswerStatus.PARTIALLY_ANSWERED if statuses.intersection({"answered","ready","partial_currency_unresolved"}) else UnifiedAnswerStatus.UNRESOLVED
    return UnifiedAnswerStatus.PARTIALLY_ANSWERED


def _excluded_documents(documents: list[ApplicableDocument]) -> list[ExcludedDocument]:
    excluded: list[ExcludedDocument] = []
    for document in documents:
        reason: str | None = None
        note: str | None = None
        if document.document_type is DocumentType.OFFICIAL_MAP:
            reason = "not_regulatory_text_evidence"
            note = f"{document.title} identifies zoning context but is not used as regulatory text evidence."
        elif document.amendment_relationship_status in {"unverified", "unresolved"}:
            reason = "unverified_legal_relationship"
            note = (
                f"{document.title} is registered as potentially relevant, but its legal relationship is not verified; "
                "it was excluded from controlling evidence."
            )
        elif not document.text_retrieval_available and not document.source_url:
            reason = "text_retrieval_unavailable"
            note = f"{document.title} is not available for scoped text retrieval."
        if reason and note:
            excluded.append(
                ExcludedDocument(
                    document_id=document.document_id,
                    title=document.title,
                    reason=reason,
                    user_facing_note=note,
                )
            )
    return excluded


def _topic_status(readiness: TopicReadinessStatus, answer_status: str) -> str:
    if readiness == TopicReadinessStatus.READY:
        return answer_status if answer_status != "answered_with_evidence" else "answered"
    return readiness.value


def _status_notes(topic_results: list[UnifiedTopicResult]) -> list[str]:
    notes: list[str] = []
    for item in topic_results:
        if item.answer_status == "blocked_missing_section":
            notes.append(f"{item.topic}: controlling section is not available in the indexed source set.")
        if item.answer_status == "requires_project_details":
            notes.append(f"{item.topic}: project-specific facts are required before giving a compliance answer.")
    return notes


def _context_summary(zoning: ZoningRecord) -> PropertyContextSummary:
    return PropertyContextSummary(
        base_zoning={"zone": zoning.base_zone, "name": None} if zoning.base_zone else None,
        redevelopment_plan={"plan": zoning.redevelopment_plan, "internal_zone": zoning.subdistrict} if zoning.redevelopment_plan else None,
        overlay=list(zoning.overlay_zones),
        historic_district=zoning.historic_district,
    )


def _combined_valid_as_of(topic_results: list[UnifiedTopicResult]) -> str | None:
    values = [item.valid_as_of for item in topic_results if item.valid_as_of]
    if any(item.audit_as_of and item.valid_as_of is None for item in topic_results):
        return None
    return max(values) if values else None


def _combined_audit_as_of(topic_results: list[UnifiedTopicResult]) -> str | None:
    values = [item.audit_as_of for item in topic_results if item.audit_as_of]
    return max(values) if values else None


def _tag_evidence(evidence: list[dict[str, Any]], *, document_priority: int) -> list[dict[str, Any]]:
    tagged = []
    for item in evidence:
        copied = dict(item)
        copied["_document_priority"] = document_priority
        tagged.append(copied)
    return tagged


def _short_section_label(section_id: str | None) -> str | None:
    if not section_id:
        return None
    match = re.search(r"S(\d+-?\d*(?:\.\d+)?)", section_id)
    if match:
        return f"§{match.group(1)}"
    return section_id


def _clean_section_label(value: Any) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    text = text.replace("§", "").strip()
    text = text.rstrip(".")
    return f"§{text}"


def _clean_section_title(value: Any) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    text = re.sub(r"^§\s*\d+-?\d*(?:\.\d+)?\.?\s*-\s*", "", text)
    return text.strip(" .-")


def _stable_id(prefix: str, *parts: str) -> str:
    digest = sha256("|".join(parts).encode("utf-8")).hexdigest()
    return f"{prefix}_{uuid5(NAMESPACE_URL, digest).hex[:12]}"


def _dedupe(values: list[str]) -> list[str]:
    return [value for value in dict.fromkeys(values) if value]


def _optional_float(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _load_phase14_fixtures() -> list[dict[str, Any]]:
    data = json.loads(PHASE14_FIXTURE_PATH.read_text(encoding="utf-8"))
    return list(data["cases"].values())


def _load_zoning_cases() -> list[dict[str, Any]]:
    return json.loads(ZONING_CASES_PATH.read_text(encoding="utf-8"))
