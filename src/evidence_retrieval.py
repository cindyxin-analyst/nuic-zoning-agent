from __future__ import annotations

from collections.abc import Callable, Iterable
from enum import Enum
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.source_ingestion import SourceType


class Topic(str, Enum):
    REGULATORY_ROUTE = "regulatory_route"
    BASE_ZONING = "base_zoning"
    REDEVELOPMENT_PLAN = "redevelopment_plan"
    SUBDISTRICT = "subdistrict"
    PERMITTED_USES = "permitted_uses"
    ACCESSORY_USES = "accessory_uses"
    PROHIBITED_USES = "prohibited_uses"
    MIN_LOT_AREA = "min_lot_area"
    MIN_LOT_WIDTH = "min_lot_width"
    MIN_LOT_DEPTH = "min_lot_depth"
    MAX_STORIES = "max_stories"
    MIN_STORIES = "min_stories"
    MAX_HEIGHT = "max_height"
    MIN_HEIGHT = "min_height"
    HEIGHT_TIERS = "height_tiers"
    FRONT_SETBACK = "front_setback"
    SIDE_SETBACK = "side_setback"
    REAR_SETBACK = "rear_setback"
    BUILDING_STEPBACK = "building_stepback"
    BUILDING_DEPTH = "building_depth"
    LOT_COVERAGE = "lot_coverage"
    BUILDING_COVERAGE = "building_coverage"
    DENSITY = "density"
    FAR = "far"
    OPEN_SPACE = "open_space"
    PARKING_MINIMUM = "parking_minimum"
    PARKING_MAXIMUM = "parking_maximum"
    PARKING_EXEMPTIONS = "parking_exemptions"
    BICYCLE_PARKING = "bicycle_parking"
    LOADING = "loading"
    STRUCTURED_PARKING = "structured_parking"
    CURB_CUT = "curb_cut"
    AFFORDABLE_HOUSING = "affordable_housing"
    HISTORIC = "historic"
    OVERLAY = "overlay"
    TRANSIT_BONUS = "transit_bonus"
    CORNER_BONUS = "corner_bonus"
    OFFICE_BONUS = "office_bonus"
    BONUS_RULES = "bonus_rules"
    TRANSIT = "transit"
    CORNER = "corner"
    VARIANCE = "variance"
    DEVIATION = "deviation"
    PLAN_AMENDMENT = "plan_amendment"
    SITE_PLAN_REVIEW = "site_plan_review"
    ZONING_REVIEW = "zoning_review"
    CONSTRUCTION_PERMIT = "construction_permit"
    BUILDING_TYPE = "building_type"
    UNIT_CAPACITY = "unit_capacity"
    ROOFTOP_EXCEPTIONS = "rooftop_exceptions"


TOPIC_SYNONYMS: dict[Topic, tuple[str, ...]] = {
    Topic.MAX_STORIES: ("maximum stories", "story limit", "stories allowed"),
    Topic.MAX_HEIGHT: ("maximum height", "height limit", "feet"),
    Topic.HEIGHT_TIERS: ("height tier", "lot area tier", "bulk table"),
    Topic.PERMITTED_USES: ("permitted uses", "principal uses", "use table"),
    Topic.LOT_COVERAGE: ("lot coverage", "coverage percentage", "building coverage"),
    Topic.PARKING_MINIMUM: ("minimum parking", "parking requirement", "spaces per"),
    Topic.PARKING_MAXIMUM: ("maximum parking", "parking cap"),
    Topic.FRONT_SETBACK: ("front setback", "front yard", "build-to"),
    Topic.HISTORIC: ("historic district", "historic preservation"),
    Topic.OVERLAY: ("overlay zone", "overlay district"),
}


class RequiredEvidenceSlot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: Topic
    required: bool = True
    dependencies: list[str] = Field(default_factory=list)
    preferred_sections: list[str] = Field(default_factory=list)
    search_terms: list[str] = Field(default_factory=list)
    expected_value_types: list[str] = Field(default_factory=list)


class QuestionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    normalized_question: str
    intent: str
    required_slots: list[RequiredEvidenceSlot]
    optional_slots: list[RequiredEvidenceSlot] = Field(default_factory=list)
    spatial_dependencies: list[str] = Field(default_factory=list)
    parcel_dependencies: list[str] = Field(default_factory=list)
    source_types: list[SourceType] = Field(default_factory=list)
    completeness_threshold: float = Field(ge=0, le=1)


def _slot(topic: Topic, *, dependencies: Iterable[str] = ()) -> RequiredEvidenceSlot:
    terms = list(TOPIC_SYNONYMS.get(topic, (topic.value.replace("_", " "),)))
    return RequiredEvidenceSlot(
        topic=topic,
        dependencies=list(dependencies),
        preferred_sections=["district regulations", "bulk standards", "tables"],
        search_terms=terms,
        expected_value_types=["number", "text", "condition"],
    )


BUILDABLE_TOPICS = (
    Topic.REGULATORY_ROUTE, Topic.BASE_ZONING, Topic.REDEVELOPMENT_PLAN,
    Topic.SUBDISTRICT, Topic.PERMITTED_USES, Topic.PROHIBITED_USES,
    Topic.MIN_LOT_AREA, Topic.MIN_LOT_WIDTH, Topic.MAX_STORIES, Topic.MAX_HEIGHT,
    Topic.HEIGHT_TIERS, Topic.FRONT_SETBACK, Topic.SIDE_SETBACK,
    Topic.REAR_SETBACK, Topic.BUILDING_STEPBACK, Topic.LOT_COVERAGE,
    Topic.DENSITY, Topic.FAR, Topic.OPEN_SPACE, Topic.PARKING_MINIMUM,
    Topic.PARKING_MAXIMUM, Topic.BICYCLE_PARKING, Topic.LOADING,
    Topic.HISTORIC, Topic.OVERLAY, Topic.SITE_PLAN_REVIEW,
)


def plan_question(question: str) -> QuestionPlan:
    normalized = " ".join(question.split())
    low = normalized.casefold()
    if "what can i build" in low:
        intent, topics, threshold = "buildable_concept", BUILDABLE_TOPICS, 0.85
        spatial = ["parcel_geometry", "frontage", "corner_lot", "transit_distance"]
        parcel = ["lot_area_sqft", "lot_width_ft", "lot_depth_ft"]
    elif "how many stories" in low or "stories are allowed" in low:
        intent = "height"
        topics = (
            Topic.MAX_STORIES, Topic.MAX_HEIGHT, Topic.HEIGHT_TIERS,
            Topic.MIN_LOT_AREA, Topic.BONUS_RULES, Topic.TRANSIT, Topic.CORNER,
            Topic.BUILDING_TYPE, Topic.ROOFTOP_EXCEPTIONS,
        )
        threshold, spatial, parcel = 0.8, ["transit_distance", "corner_lot"], ["lot_area_sqft"]
    elif "parking" in low:
        intent = "parking"
        topics = (
            Topic.PARKING_MINIMUM, Topic.PARKING_MAXIMUM,
            Topic.PARKING_EXEMPTIONS, Topic.MIN_LOT_WIDTH, Topic.CURB_CUT,
            Topic.BICYCLE_PARKING, Topic.LOADING, Topic.STRUCTURED_PARKING,
        )
        threshold, spatial, parcel = 0.8, ["curb", "right_of_way"], ["lot_width_ft"]
    elif "historic" in low or "overlay" in low:
        intent, topics, threshold = "overlay", (Topic.HISTORIC, Topic.OVERLAY), 1.0
        spatial, parcel = ["official_overlay_intersection"], []
    elif "variance" in low or "relief" in low:
        intent, topics, threshold = "relief", (
            Topic.VARIANCE, Topic.DEVIATION, Topic.PLAN_AMENDMENT,
            Topic.PERMITTED_USES, Topic.MAX_STORIES, Topic.MAX_HEIGHT,
        ), 0.8
        spatial, parcel = [], []
    elif "renovat" in low:
        intent, topics, threshold = "renovation", (
            Topic.PERMITTED_USES, Topic.HISTORIC, Topic.OVERLAY,
            Topic.ZONING_REVIEW, Topic.CONSTRUCTION_PERMIT,
        ), 0.8
        spatial, parcel = [], ["existing_legal_use", "existing_footprint"]
    else:
        intent, topics, threshold = "property_question", (
            Topic.PERMITTED_USES, Topic.REGULATORY_ROUTE,
        ), 0.75
        spatial, parcel = [], []
    return QuestionPlan(
        normalized_question=normalized,
        intent=intent,
        required_slots=[_slot(topic) for topic in topics],
        spatial_dependencies=spatial,
        parcel_dependencies=parcel,
        source_types=[
            SourceType.NATIVE_PDF, SourceType.SCANNED_PDF,
            SourceType.MUNICODE, SourceType.WEBSITE, SourceType.MAP,
        ],
        completeness_threshold=threshold,
    )


class ResolutionStatus(str, Enum):
    VERIFIED = "verified"
    CONDITIONAL = "conditional"
    NO_REQUIREMENT = "no_requirement"
    NOT_SEPARATELY_REGULATED = "not_separately_regulated"
    NOT_APPLICABLE = "not_applicable"
    NOT_DETECTED = "not_detected"
    UNRESOLVED = "unresolved"
    CONFLICTING = "conflicting"
    SOURCE_RETRIEVAL_FAILED = "source_retrieval_failed"
    LOW_OCR_CONFIDENCE = "low_ocr_confidence"


class RetrievalAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage: str
    topic: Topic
    query: str
    result_count: int
    provider: str


class EvidenceRecord(BaseModel):
    model_config = ConfigDict(extra="allow")
    evidence_id: str
    document_id: str
    zone_id: str | None = None
    section_path: list[str] = Field(default_factory=list)
    page: int | None = None
    table: str | None = None
    effective_status: str | None = None
    text: str
    score: float = 0
    retrieval_stages: list[str] = Field(default_factory=list)


class EvidenceSlotResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: Topic
    status: ResolutionStatus
    evidence: list[EvidenceRecord] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    missing_reason: str | None = None
    retrieval_attempts: list[RetrievalAttempt] = Field(default_factory=list)


class EvidenceBundle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: QuestionPlan
    controlling_document_ids: list[str]
    slots: list[EvidenceSlotResult]
    completeness: float
    retrieval_trace: list[RetrievalAttempt]


Retriever = Callable[[str, Topic, str, dict[str, Any]], list[dict[str, Any]]]


def retrieve_evidence_bundle(
    property_context: dict[str, Any],
    question_plan: QuestionPlan,
    *,
    retriever: Retriever,
) -> EvidenceBundle:
    """Orchestrate existing retrieval providers; this is not a second index."""
    documents = list(property_context.get("controlling_document_ids") or [])
    zone = property_context.get("zone_id")
    stages = (
        "applicability", "exact_section", "table", "keyword", "vector",
        "cross_reference", "adjacent_context",
    )
    slot_results: list[EvidenceSlotResult] = []
    trace: list[RetrievalAttempt] = []
    for slot in question_plan.required_slots:
        found: dict[str, EvidenceRecord] = {}
        attempts: list[RetrievalAttempt] = []
        query = " ".join(slot.search_terms)
        for stage in stages:
            rows = retriever(stage, slot.topic, query, property_context)
            attempt = RetrievalAttempt(
                stage=stage, topic=slot.topic, query=query,
                result_count=len(rows), provider="existing_retrieval_adapter",
            )
            attempts.append(attempt)
            trace.append(attempt)
            for row in rows:
                if documents and row.get("document_id") not in documents:
                    continue
                row_zone = row.get("zone_id")
                if zone and row_zone and _zone_key(row_zone) != _zone_key(str(zone)):
                    continue
                evidence_id = str(row.get("evidence_id") or row.get("chunk_id"))
                if not evidence_id or not row.get("document_id"):
                    continue
                record = EvidenceRecord(
                    evidence_id=evidence_id,
                    document_id=str(row["document_id"]),
                    zone_id=row_zone,
                    section_path=list(row.get("section_path") or []),
                    page=row.get("page") or row.get("page_number"),
                    table=row.get("table") or row.get("table_title"),
                    effective_status=row.get("effective_status"),
                    text=str(row.get("text") or ""),
                    score=float(row.get("score") or row.get("retrieval_score") or 0),
                    retrieval_stages=[stage],
                )
                if evidence_id in found:
                    found[evidence_id].retrieval_stages.append(stage)
                    found[evidence_id].score = max(found[evidence_id].score, record.score)
                else:
                    found[evidence_id] = record
        # Required targeted re-retrieval occurs before unresolved is emitted.
        if not found:
            for stage in (
                "second_pass_heading", "second_pass_exact_phrase",
                "second_pass_table", "second_pass_adjacent",
                "second_pass_cross_reference", "second_pass_ocr",
                "second_pass_alternate_provider",
            ):
                rows = retriever(stage, slot.topic, query, property_context)
                attempt = RetrievalAttempt(
                    stage=stage, topic=slot.topic, query=query,
                    result_count=len(rows), provider="existing_retrieval_adapter",
                )
                attempts.append(attempt)
                trace.append(attempt)
                for row in rows:
                    if documents and row.get("document_id") not in documents:
                        continue
                    if zone and row.get("zone_id") and _zone_key(str(row["zone_id"])) != _zone_key(str(zone)):
                        continue
                    evidence_id = str(row.get("evidence_id") or row.get("chunk_id"))
                    if evidence_id and row.get("document_id"):
                        found[evidence_id] = EvidenceRecord(
                            evidence_id=evidence_id, document_id=str(row["document_id"]),
                            zone_id=row.get("zone_id"),
                            section_path=list(row.get("section_path") or []),
                            page=row.get("page") or row.get("page_number"),
                            table=row.get("table") or row.get("table_title"),
                            effective_status=row.get("effective_status"),
                            text=str(row.get("text") or ""),
                            score=float(row.get("score") or 0),
                            retrieval_stages=[stage],
                        )
                if found:
                    break
        evidence = sorted(found.values(), key=lambda item: item.score, reverse=True)
        slot_results.append(EvidenceSlotResult(
            topic=slot.topic,
            status=ResolutionStatus.VERIFIED if evidence else ResolutionStatus.UNRESOLVED,
            evidence=evidence,
            dependencies=slot.dependencies,
            missing_reason=None if evidence else "targeted_retrieval_exhausted",
            retrieval_attempts=attempts,
        ))
    resolved = sum(item.status not in {
        ResolutionStatus.UNRESOLVED, ResolutionStatus.SOURCE_RETRIEVAL_FAILED,
        ResolutionStatus.NOT_DETECTED,
    } for item in slot_results)
    return EvidenceBundle(
        plan=question_plan,
        controlling_document_ids=documents,
        slots=slot_results,
        completeness=resolved / max(len(slot_results), 1),
        retrieval_trace=trace,
    )


def _zone_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())
