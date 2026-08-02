from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.document_resolver import normalize_lookup_key
from src.ordinance_reconciliation import reconcile_zone
from src.retrieval_scope import resolve_retrieval_scope
from src.schemas.base_zoning import (
    BaseZoningAnswer,
    BaseZoningDistrictDefinition,
    BaseZoningQuestionPlan,
    BaseZoningTopic,
    ScopedTopicRetrievalRequest,
    SectionRole,
    TopicReadinessStatus,
    TopicEvidenceBundle,
)
from src.schemas.uncodified_ordinances import UncodifiedOrdinanceInventory
from src.zoning_retrieval import search_chunks


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DISTRICT_REGISTRY_PATH = PROJECT_ROOT / "data" / "base_zoning_districts.json"
INVENTORY_PATH = PROJECT_ROOT / "storage" / "extracted" / "jersey_city_uncodified_ordinances.json"


TOPIC_QUERY = {
    BaseZoningTopic.PRINCIPAL_PERMITTED_USES: "principal permitted conditional accessory prohibited uses",
    BaseZoningTopic.CONDITIONAL_USES: "conditional use special approval permitted use",
    BaseZoningTopic.BUILDING_HEIGHT: "maximum building height feet stories",
    BaseZoningTopic.MAXIMUM_STORIES: "maximum stories number of stories",
    BaseZoningTopic.SETBACKS: "front side rear yard setback build-to line",
    BaseZoningTopic.BUILDING_COVERAGE: "building coverage lot coverage percentage",
    BaseZoningTopic.LOT_SIZE: "lot area lot width lot depth minimum",
    BaseZoningTopic.PARKING: "off-street parking loading bicycle parking required spaces",
    BaseZoningTopic.ACCESSORY_STRUCTURES: "accessory structures accessory uses fences walls",
    BaseZoningTopic.NONCONFORMING: "nonconforming use structure lot continuation abandonment reconstruction",
    BaseZoningTopic.NONCONFORMING_USE: "nonconforming use continuation abandonment",
    BaseZoningTopic.NONCONFORMING_STRUCTURE: "nonconforming structure addition reconstruction damage",
    BaseZoningTopic.NONCONFORMING_LOT: "nonconforming lot undersized lot",
    BaseZoningTopic.PROCEDURES: "variance waiver approval procedure permit",
    BaseZoningTopic.ZONING_PERMIT: "zoning permit administrative officer certificate",
    BaseZoningTopic.SITE_PLAN_REVIEW: "site plan review approval application planning board",
    BaseZoningTopic.CONDITIONAL_USE_APPROVAL: "conditional use approval planning board board of adjustment",
    BaseZoningTopic.VARIANCE: "variance waiver approval standards",
    BaseZoningTopic.DEFINITIONS: "definitions terms",
    BaseZoningTopic.HISTORIC_REQUIREMENTS: "historic preservation design standards alterations demolition certificate appropriateness",
    BaseZoningTopic.OVERLAY_REQUIREMENTS: "overlay district requirements",
}

TOPIC_TO_SCOPE = {
    BaseZoningTopic.PRINCIPAL_PERMITTED_USES: "principal_permitted_uses",
    BaseZoningTopic.CONDITIONAL_USES: "conditional_uses",
    BaseZoningTopic.BUILDING_HEIGHT: "building_height",
    BaseZoningTopic.MAXIMUM_STORIES: "maximum_stories",
    BaseZoningTopic.SETBACKS: "setbacks",
    BaseZoningTopic.BUILDING_COVERAGE: "building_coverage",
    BaseZoningTopic.LOT_SIZE: "lot_size_thresholds",
    BaseZoningTopic.PARKING: "parking",
    BaseZoningTopic.ACCESSORY_STRUCTURES: "accessory_structures",
    BaseZoningTopic.NONCONFORMING: "nonconforming",
    BaseZoningTopic.NONCONFORMING_USE: "nonconforming_use",
    BaseZoningTopic.NONCONFORMING_STRUCTURE: "nonconforming_structure",
    BaseZoningTopic.NONCONFORMING_LOT: "nonconforming_lot",
    BaseZoningTopic.PROCEDURES: "procedures",
    BaseZoningTopic.ZONING_PERMIT: "zoning_permit",
    BaseZoningTopic.SITE_PLAN_REVIEW: "site_plan_review",
    BaseZoningTopic.CONDITIONAL_USE_APPROVAL: "conditional_use_approval",
    BaseZoningTopic.VARIANCE: "variance",
    BaseZoningTopic.DEFINITIONS: "definitions",
    BaseZoningTopic.HISTORIC_REQUIREMENTS: "historic_requirements",
    BaseZoningTopic.OVERLAY_REQUIREMENTS: "overlay_requirements",
}

TOPIC_TO_ASSERTION = {
    BaseZoningTopic.BUILDING_HEIGHT: ["maximum_building_height"],
    BaseZoningTopic.MAXIMUM_STORIES: ["maximum_stories"],
    BaseZoningTopic.PRINCIPAL_PERMITTED_USES: ["permitted_principal_use"],
    BaseZoningTopic.CONDITIONAL_USES: ["permitted_principal_use"],
    BaseZoningTopic.PARKING: ["parking_requirement"],
    BaseZoningTopic.ACCESSORY_STRUCTURES: ["unknown"],
    BaseZoningTopic.PROCEDURES: [],
    BaseZoningTopic.NONCONFORMING_USE: [],
    BaseZoningTopic.NONCONFORMING_STRUCTURE: [],
    BaseZoningTopic.NONCONFORMING_LOT: [],
    BaseZoningTopic.ZONING_PERMIT: [],
    BaseZoningTopic.SITE_PLAN_REVIEW: [],
    BaseZoningTopic.CONDITIONAL_USE_APPROVAL: [],
    BaseZoningTopic.VARIANCE: [],
}

DEFAULT_BUILD_TOPICS = [
    BaseZoningTopic.PRINCIPAL_PERMITTED_USES,
    BaseZoningTopic.CONDITIONAL_USES,
    BaseZoningTopic.BUILDING_HEIGHT,
    BaseZoningTopic.MAXIMUM_STORIES,
    BaseZoningTopic.SETBACKS,
    BaseZoningTopic.BUILDING_COVERAGE,
    BaseZoningTopic.PARKING,
    BaseZoningTopic.ACCESSORY_STRUCTURES,
    BaseZoningTopic.PROCEDURES,
    BaseZoningTopic.NONCONFORMING_USE,
    BaseZoningTopic.NONCONFORMING_STRUCTURE,
    BaseZoningTopic.ZONING_PERMIT,
    BaseZoningTopic.SITE_PLAN_REVIEW,
    BaseZoningTopic.CONDITIONAL_USE_APPROVAL,
    BaseZoningTopic.VARIANCE,
]


class BaseZoningPipelineError(Exception):
    """Raised when base zoning Q&A cannot be scoped safely."""


def load_base_zoning_districts(path: str | Path = DISTRICT_REGISTRY_PATH) -> dict[str, BaseZoningDistrictDefinition]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {
        code: BaseZoningDistrictDefinition.model_validate(value)
        for code, value in data.get("districts", {}).items()
    }


def canonicalize_base_zone(zone: str, districts: dict[str, BaseZoningDistrictDefinition] | None = None) -> str:
    district_map = districts or load_base_zoning_districts()
    lookup: dict[str, str] = {}
    for code, definition in district_map.items():
        for value in [code, *definition.gis_values, *definition.aliases]:
            key = normalize_lookup_key(value)
            if key in lookup and lookup[key] != code:
                raise BaseZoningPipelineError(f"duplicate base-zone alias: {value}")
            lookup[key] = code
    key = normalize_lookup_key(zone)
    if key not in lookup:
        raise BaseZoningPipelineError(f"unknown base zoning district: {zone}")
    return lookup[key]


def decompose_base_zoning_question(
    question: str,
    *,
    district: str,
    historic: bool = False,
    overlays: list[str] | None = None,
) -> BaseZoningQuestionPlan:
    lower = question.lower()
    if "what can i build" in lower or "development" in lower or "build here" in lower:
        topics = list(DEFAULT_BUILD_TOPICS)
    elif "height" in lower or "stor" in lower:
        topics = [BaseZoningTopic.BUILDING_HEIGHT, BaseZoningTopic.MAXIMUM_STORIES]
    elif "parking" in lower:
        topics = [BaseZoningTopic.PARKING]
    elif "use" in lower or "residential" in lower or "mixed-use" in lower or "mixed use" in lower:
        topics = [BaseZoningTopic.PRINCIPAL_PERMITTED_USES, BaseZoningTopic.CONDITIONAL_USES]
    else:
        topics = [BaseZoningTopic.GENERAL_DEVELOPMENT_CONSTRAINTS]
    if historic:
        topics.append(BaseZoningTopic.HISTORIC_REQUIREMENTS)
    if overlays:
        topics.append(BaseZoningTopic.OVERLAY_REQUIREMENTS)
    topics = list(dict.fromkeys(topics))
    return BaseZoningQuestionPlan(
        original_question=question,
        intent="development_potential" if len(topics) > 1 else "single_topic",
        district=district,
        subquestions=[_subquestion(topic) for topic in topics],
        topic_categories=topics,
        property_fact_dependencies=["base_zone", "redevelopment_plan_absent"],
    )


def build_topic_request(
    *,
    district: str,
    topic: BaseZoningTopic,
    document_id: str = "jersey_city_ldo",
) -> ScopedTopicRetrievalRequest:
    scope_key = TOPIC_TO_SCOPE.get(topic, topic.value)
    scope = resolve_retrieval_scope(document_id=document_id, context_name=district, question_category=scope_key)
    roles = _section_roles(document_id=document_id, context_name=district, section_ids=scope.allowed_section_ids)
    return ScopedTopicRetrievalRequest(
        document_id=document_id,
        district=district,
        topic=topic,
        assertion_types=TOPIC_TO_ASSERTION.get(topic, []),
        allowed_section_ids=scope.allowed_section_ids,
        section_roles=roles,
        scope_fallback_used=scope.scope_fallback_used,
        diagnostics=scope.scope_diagnostics,
    )


def answer_base_zoning_question(
    *,
    base_zone: str,
    question: str,
    address: str | None = None,
    historic_district: str | None = None,
    overlays: list[str] | None = None,
    top_k_per_topic: int = 4,
) -> BaseZoningAnswer:
    canonical = canonicalize_base_zone(base_zone)
    plan = decompose_base_zoning_question(
        question, district=canonical, historic=bool(historic_district), overlays=overlays or []
    )
    inventory = _load_inventory()
    district_definition = load_base_zoning_districts()[canonical]
    from src.base_zoning_readiness import build_base_zoning_readiness_matrix, classify_topic_readiness

    readiness_matrix = build_base_zoning_readiness_matrix(districts=[canonical])
    bundles: list[TopicEvidenceBundle] = []
    aggregate: dict[str, list[str]] = {}
    unresolved: list[str] = []
    for topic in plan.topic_categories:
        request = build_topic_request(district=canonical, topic=topic)
        evidence = _retrieve_topic_evidence(request, top_k=top_k_per_topic)
        reconciliation = _topic_reconciliation(inventory, canonical, request)
        status = "answered_with_evidence" if evidence else "unresolved_no_evidence"
        if request.scope_fallback_used:
            status = "partial_controlled_fallback"
        if reconciliation and not reconciliation.get("reconciliation_complete", False):
            status = "partial_currency_unresolved" if evidence else "unresolved_currency"
        indexed = bool(evidence)
        readiness, readiness_notes = classify_topic_readiness(
            district=canonical,
            district_type=district_definition.district_type,
            topic=topic,
            section_ids=request.allowed_section_ids,
            scope_fallback_used=request.scope_fallback_used,
            indexed=indexed,
        )
        answer_text = _topic_answer(topic=topic, readiness=readiness, evidence_count=len(evidence))
        if readiness in {
            TopicReadinessStatus.BLOCKED_MISSING_SECTION,
            TopicReadinessStatus.BLOCKED_MISSING_EVIDENCE,
            TopicReadinessStatus.BLOCKED_CURRENCY,
            TopicReadinessStatus.REQUIRES_PROJECT_DETAILS,
            TopicReadinessStatus.PARTIAL,
        }:
            status = readiness.value
        if status.startswith("unresolved") or status.startswith("partial"):
            unresolved.append(topic.value)
        elif readiness != TopicReadinessStatus.READY:
            unresolved.append(topic.value)
        source_indexes = list(range(len(evidence)))
        bundles.append(TopicEvidenceBundle(
            topic=topic,
            request=request,
            evidence=evidence,
            answer_status=status,
            readiness=readiness,
            answer=answer_text,
            requires_project_details=readiness == TopicReadinessStatus.REQUIRES_PROJECT_DETAILS,
            document_ids=sorted({str(item.get("document_id", request.document_id)) for item in evidence}) or [request.document_id],
            section_ids=sorted({str(item.get("section_id")) for item in evidence if item.get("section_id")}) or request.allowed_section_ids,
            source_indexes=source_indexes,
            currency_status="unresolved" if status in {"partial_currency_unresolved", "unresolved_currency"} else "not_checked" if not reconciliation else "checked",
            valid_as_of=reconciliation.get("valid_as_of") if reconciliation else None,
            audit_as_of=reconciliation.get("audit_as_of") if reconciliation else None,
            blocking_diagnostics=readiness_notes,
            reconciliation=reconciliation,
            diagnostics=[*request.diagnostics, *readiness_notes],
        ))
        aggregate[topic.value] = request.allowed_section_ids
    return BaseZoningAnswer(
        address=address,
        district=canonical,
        applicable_document_ids=["jersey_city_ldo"],
        question_plan=plan,
        topic_bundles=bundles,
        aggregate_sections=aggregate,
        readiness_matrix=readiness_matrix,
        unresolved_topics=unresolved,
        diagnostics=[],
    )


def _retrieve_topic_evidence(request: ScopedTopicRetrievalRequest, *, top_k: int) -> list[dict[str, Any]]:
    query = TOPIC_QUERY.get(request.topic, request.topic.value.replace("_", " "))
    if not request.allowed_section_ids:
        return []
    if request.topic == BaseZoningTopic.HISTORIC_REQUIREMENTS and request.district == "H":
        evidence_by_chunk: dict[str, dict[str, Any]] = {}
        section_queries = {
            "CH345ZO_ARTVZODEST_S345-58HHIDI": "H Historic District base district",
            "CH345ZO_ARTVZODEST_S345-59.6HIDIOV": "Historic Districts Overlay",
            "CH345ZO_ARTVZODEST_S345-71HIDEST": "historic design standards alterations demolition",
        }
        for section_id in request.allowed_section_ids:
            scoped_query = section_queries.get(section_id, query)
            for item in search_chunks(
                query=scoped_query,
                allowed_document_ids=[request.document_id],
                allowed_section_ids=[section_id],
                top_k=1,
            ):
                evidence_by_chunk[str(item["chunk_id"])] = item
        return list(evidence_by_chunk.values())[:top_k]
    return search_chunks(
        query=query,
        allowed_document_ids=[request.document_id],
        allowed_section_ids=request.allowed_section_ids,
        top_k=top_k,
    )


def _topic_reconciliation(
    inventory: UncodifiedOrdinanceInventory,
    district: str,
    request: ScopedTopicRetrievalRequest,
) -> dict[str, Any] | None:
    if not request.assertion_types:
        return None
    result = reconcile_zone(inventory, zone=district, assertion_type=request.assertion_types[0])
    return result.model_dump(mode="json")


def _load_inventory() -> UncodifiedOrdinanceInventory:
    return UncodifiedOrdinanceInventory.model_validate_json(INVENTORY_PATH.read_text(encoding="utf-8"))


def _subquestion(topic: BaseZoningTopic) -> str:
    labels = {
        BaseZoningTopic.PRINCIPAL_PERMITTED_USES: "What principal uses are permitted?",
        BaseZoningTopic.CONDITIONAL_USES: "What conditional or specially approved uses may be possible?",
        BaseZoningTopic.BUILDING_HEIGHT: "What building height limit applies?",
        BaseZoningTopic.MAXIMUM_STORIES: "What story limit applies?",
        BaseZoningTopic.SETBACKS: "What setbacks apply?",
        BaseZoningTopic.BUILDING_COVERAGE: "What coverage limits apply?",
        BaseZoningTopic.PARKING: "What parking or loading requirements may apply?",
        BaseZoningTopic.ACCESSORY_STRUCTURES: "What accessory uses or structures may be allowed?",
        BaseZoningTopic.NONCONFORMING_USE: "Could a nonconforming use affect the project?",
        BaseZoningTopic.NONCONFORMING_STRUCTURE: "Could a nonconforming structure affect the project?",
        BaseZoningTopic.NONCONFORMING_LOT: "Could a nonconforming lot affect the project?",
        BaseZoningTopic.PROCEDURES: "What approvals, permits, waivers, or variances may be required?",
        BaseZoningTopic.ZONING_PERMIT: "Is a zoning permit procedure implicated?",
        BaseZoningTopic.SITE_PLAN_REVIEW: "Is site plan review implicated?",
        BaseZoningTopic.CONDITIONAL_USE_APPROVAL: "Is conditional-use approval implicated?",
        BaseZoningTopic.HISTORIC_REQUIREMENTS: "What historic district requirements apply?",
        BaseZoningTopic.OVERLAY_REQUIREMENTS: "What overlay requirements apply?",
    }
    return labels.get(topic, topic.value.replace("_", " ").title())


def _topic_answer(*, topic: BaseZoningTopic, readiness: TopicReadinessStatus, evidence_count: int) -> str:
    if topic in {BaseZoningTopic.NONCONFORMING_USE, BaseZoningTopic.NONCONFORMING_STRUCTURE, BaseZoningTopic.NONCONFORMING_LOT}:
        return (
            "The indexed LDO material is not enough to make a property-specific nonconforming determination. "
            "Treat this as a diligence flag requiring verified existing-use, structure, lot, permit, abandonment, and damage history."
        )
    if topic == BaseZoningTopic.ZONING_PERMIT:
        return "No standalone zoning-permit procedure section is available in the current indexed Chapter 345 source set."
    if topic == BaseZoningTopic.SITE_PLAN_REVIEW:
        return "The indexed source set contains scattered site-plan references but not a complete controlling site-plan procedure section."
    if topic == BaseZoningTopic.CONDITIONAL_USE_APPROVAL:
        return (
            "Conditional-use evidence is scoped at the district-rule level where available, but approval applicability depends on the proposed use "
            "and board/procedure facts."
        )
    if readiness == TopicReadinessStatus.NOT_APPLICABLE:
        return "This topic is not applicable for the current district classification."
    if evidence_count:
        return "Evidence-backed topic bundle available from scoped official ordinance sections."
    return "No scoped evidence was retrieved for this topic."


def _section_roles(*, document_id: str, context_name: str, section_ids: list[str]) -> dict[str, SectionRole]:
    data = json.loads((PROJECT_ROOT / "data" / "retrieval_scope_registry.json").read_text(encoding="utf-8"))
    entry = data["documents"].get(document_id, {})
    aliases = {normalize_lookup_key(k): v for k, v in entry.get("context_aliases", {}).items()}
    key = aliases.get(normalize_lookup_key(context_name), normalize_lookup_key(context_name))
    binding = entry.get("context_bindings", {}).get(key, {})
    configured = binding.get("section_roles", {})
    roles: dict[str, SectionRole] = {}
    for section_id in section_ids:
        if section_id in configured:
            roles[section_id] = SectionRole(configured[section_id])
        elif "S345-6DE" in section_id:
            roles[section_id] = SectionRole.GENERAL_DEFINITION
        elif "S345-70" in section_id:
            roles[section_id] = SectionRole.PARKING_RULE
        elif "S345-39" in section_id:
            roles[section_id] = SectionRole.PROCEDURE_RULE
        elif "S345-59" in section_id:
            roles[section_id] = SectionRole.OVERLAY_RULE
        elif "S345-71" in section_id:
            roles[section_id] = SectionRole.HISTORIC_RULE
        elif "S345-60" in section_id or "S345-62" in section_id or "S345-63" in section_id:
            roles[section_id] = SectionRole.GENERAL_SUPPLEMENT
        else:
            roles[section_id] = SectionRole.CONTROLLING_DISTRICT_RULE
    return roles
