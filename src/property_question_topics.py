from __future__ import annotations

import re
from enum import Enum


class PropertyQuestionTopic(str, Enum):
    PERMITTED_USES = "permitted_uses"
    ACCESSORY_USES = "accessory_uses"
    PROHIBITED_USES = "prohibited_uses"
    MAX_STORIES = "max_stories"
    MAX_HEIGHT = "max_height"
    MIN_HEIGHT = "min_height"
    LOT_AREA_DEPENDENCY = "lot_area_dependency"
    TRANSIT_BONUS_DEPENDENCY = "transit_bonus_dependency"
    LOT_COVERAGE = "lot_coverage"
    FRONT_SETBACK = "front_setback"
    REAR_SETBACK = "rear_setback"
    SIDE_SETBACK = "side_setback"
    BUILDING_STEPBACK = "building_stepback"
    MIN_LOT_AREA = "min_lot_area"
    MIN_LOT_WIDTH = "min_lot_width"
    MIN_LOT_DEPTH = "min_lot_depth"
    DENSITY = "density"
    FAR = "far"
    OPEN_SPACE = "open_space"
    BUILDING_TYPE = "building_type"
    PARKING = "parking"
    BICYCLE_PARKING = "bicycle_parking"
    ACCESS_RESTRICTIONS = "access_restrictions"
    OVERLAY = "overlay"
    HISTORIC = "historic"
    VARIANCE = "variance"
    DEVIATION = "deviation"
    SITE_PLAN_REVIEW = "site_plan_review"
    ZONING_PERMIT = "zoning_permit"
    APPLICABLE_DOCUMENTS = "applicable_documents"
    DEVELOPMENT_ENVELOPE = "development_envelope"
    UNIT_CAPACITY = "unit_capacity"
    GENERAL_FEASIBILITY = "general_feasibility"


_ALL_DEVELOPMENT_TOPICS = tuple(PropertyQuestionTopic)


def normalize_property_question(question: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", question.casefold())).strip()


def classify_question_topics(question: str) -> list[PropertyQuestionTopic]:
    """Deterministic, punctuation-insensitive topic mapping shared by all Q&A modes."""
    text = normalize_property_question(question)
    if re.search(
        r"\b(what|which)\s+(can|could|may)\s+(i|we|you)?\s*(build|develop)\b|"
        r"\bwhat\s+can\s+be\s+built\b|"
        r"\bwhat\s+could\s+be\s+developed\b|"
        r"\bdevelopment (potential|feasibility|analysis|options|envelope)\b|"
        r"\bshow (?:the )?buildable envelope\b|"
        r"\bwhat development is permitted here\b|"
        r"\bpreliminary development (analysis|envelope)\b|"
        r"\bhow many units might fit\b|"
        r"\bby right potential\b|"
        r"\bshow development options\b",
        text,
    ):
        return list(_ALL_DEVELOPMENT_TOPICS)

    topics: list[PropertyQuestionTopic] = []

    def add(*values: PropertyQuestionTopic) -> None:
        for value in values:
            if value not in topics:
                topics.append(value)


    if re.search(r"\b(story|stories|storey|storeys|floors?)\b", text):
        add(
            PropertyQuestionTopic.MAX_STORIES,
            PropertyQuestionTopic.MAX_HEIGHT,
            PropertyQuestionTopic.MIN_HEIGHT,
            PropertyQuestionTopic.LOT_AREA_DEPENDENCY,
            PropertyQuestionTopic.TRANSIT_BONUS_DEPENDENCY,
        )
    if re.search(r"\b(max(imum)?\s+)?(height|tall)\b", text):
        add(
            PropertyQuestionTopic.MAX_HEIGHT,
            PropertyQuestionTopic.MAX_STORIES,
            PropertyQuestionTopic.MIN_HEIGHT,
            PropertyQuestionTopic.LOT_AREA_DEPENDENCY,
            PropertyQuestionTopic.TRANSIT_BONUS_DEPENDENCY,
        )
    if re.search(
        r"\b(allowed|permitted|principal|conditional)\s+uses?\b|"
        r"\buses?\s+(?:are\s+)?(allowed|permitted)\b",
        text,
    ):
        add(PropertyQuestionTopic.PERMITTED_USES, PropertyQuestionTopic.ACCESSORY_USES)
    if "prohibited use" in text:
        add(PropertyQuestionTopic.PROHIBITED_USES)
    if "parking" in text:
        add(
            PropertyQuestionTopic.PARKING,
            PropertyQuestionTopic.BICYCLE_PARKING,
            PropertyQuestionTopic.ACCESS_RESTRICTIONS,
        )
    if "setback" in text or re.search(r"\byards?\b", text):
        if "front" in text:
            add(PropertyQuestionTopic.FRONT_SETBACK)
        elif "side" in text:
            add(PropertyQuestionTopic.SIDE_SETBACK)
        elif "rear" in text:
            add(PropertyQuestionTopic.REAR_SETBACK)
        else:
            add(
                PropertyQuestionTopic.FRONT_SETBACK,
                PropertyQuestionTopic.SIDE_SETBACK,
                PropertyQuestionTopic.REAR_SETBACK,
                PropertyQuestionTopic.BUILDING_STEPBACK,
            )
    if "lot coverage" in text or "building coverage" in text or text == "coverage":
        add(PropertyQuestionTopic.LOT_COVERAGE)
    if "lot area" in text or "lot size" in text:
        add(PropertyQuestionTopic.MIN_LOT_AREA)
    if "lot width" in text:
        add(PropertyQuestionTopic.MIN_LOT_WIDTH)
    if "lot depth" in text:
        add(PropertyQuestionTopic.MIN_LOT_DEPTH)
    if "density" in text or "units per acre" in text:
        add(PropertyQuestionTopic.DENSITY)
    if re.search(r"\bfar\b|floor area ratio", text):
        add(PropertyQuestionTopic.FAR)
    if "unit" in text and re.search(r"\b(how many|possible|capacity|maximum|max)\b", text):
        add(PropertyQuestionTopic.UNIT_CAPACITY, PropertyQuestionTopic.DENSITY)
    if "overlay" in text or "historic" in text:
        add(
            PropertyQuestionTopic.OVERLAY,
            PropertyQuestionTopic.HISTORIC,
            PropertyQuestionTopic.APPLICABLE_DOCUMENTS,
        )
    if re.search(r"\bvariance\b|\brelief\b|\bdeviation\b|\bwaiver\b", text):
        add(
            PropertyQuestionTopic.VARIANCE,
            PropertyQuestionTopic.DEVIATION,
            PropertyQuestionTopic.SITE_PLAN_REVIEW,
        )
    if "site plan" in text:
        add(PropertyQuestionTopic.SITE_PLAN_REVIEW)
    if re.search(r"\bzoning permits?\b", text):
        add(PropertyQuestionTopic.ZONING_PERMIT)
    return topics or [PropertyQuestionTopic.GENERAL_FEASIBILITY]


def is_development_analysis_question(question: str) -> bool:
    topics = classify_question_topics(question)
    return len(topics) == len(_ALL_DEVELOPMENT_TOPICS) and set(topics) == set(_ALL_DEVELOPMENT_TOPICS)


def is_planning_precedent_question(question: str) -> bool:
    """Separate Phase 25 intent so the stable zoning-topic enum is unchanged."""
    text = normalize_property_question(question)
    return bool(re.search(
        r"\b(similar projects?|comparable approvals?|previous approvals?|"
        r"planning board cases?|zoning board cases?|variances? approved nearby|"
        r"conditions? (?:were )?imposed|approved before|precedent|approval risk|"
        r"similar development)\b", text,
    ))


def classify_approval_question(question: str) -> str | None:
    """Route Phase 26 intents without changing the stable zoning-topic enum."""
    text = normalize_property_question(question)
    groups = {
        "sewer_capacity": ("sewer capacity", "capacity available"),
        "code_compliance": ("code compliant", "building code", "code compliance"),
        "board_route": ("which board", "planning board approval", "zoning board"),
        "utility_review": ("jcmua", "water service", "sewer", "utility"),
        "professionals": ("need an architect", "what professionals", "need a lawyer", "need an engineer"),
        "approval_sequence": ("what should i do first", "approval sequence", "what approvals", "approval path"),
        "missing_information": ("information is missing", "what is missing"),
        "implementation_complexity": ("how difficult", "implementation complexity"),
        "permit": ("building permit", "permit required"),
        "variance": ("need a variance", "variance required"),
    }
    return next((intent for intent, terms in groups.items() if any(term in text for term in terms)), None)


def approval_question_guardrail(intent: str, result: dict) -> str:
    if intent == "sewer_capacity":
        return ("Public information identifies the review path. Site-specific water and sewer "
                "capacity is not verified. JCMUA confirmation is required.")
    if intent == "code_compliance":
        missing = result.get("missing_project_information", [])
        return ("Zoning compliance and building-code compliance are different. Only preliminary "
                "screening is complete; architect/code-official review is required. Missing: "
                + (", ".join(missing) or "project-specific construction documents") + ".")
    return "This is preliminary approval-path screening and requires applicable agency confirmation."


def classify_financial_question(question: str) -> str | None:
    text = normalize_property_question(question)
    groups = {
        "financial_feasibility": ("financial feasibility", "financially feasible"),
        "development_cost": ("how much will it cost", "development cost", "construction cost"),
        "expected_rent": ("what rent can i get", "expected rent", "market rent"),
        "revenue": ("revenue", "gross income"),
        "noi": ("noi", "net operating income"),
        "operating_expenses": ("operating expense",),
        "yield_on_cost": ("yield on cost",),
        "cost_per_unit": ("cost per unit",),
        "affordable_housing_cost": ("affordable housing cost", "affordable contribution"),
        "sensitivity": ("sensitivity", "rent increase", "cost increase"),
        "scenario_comparison": ("compare financial", "scenario more expensive"),
        "target_yield": ("target yield",),
        "break_even_rent": ("break-even rent", "break even rent"),
    }
    return next((intent for intent, terms in groups.items() if any(term in text for term in terms)), None)


def financial_question_guardrail(intent: str, source_type: str | None = None) -> str:
    if intent == "development_cost":
        return "This is a preliminary planning cost based on identified assumptions and priced scope, not a contractor bid; unpriced risks and missing inputs remain."
    if intent == "expected_rent":
        return f"Rent source: {source_type or 'Not Verified'}. Public benchmarks are not project-achievable rent; broker market study or appraisal confirmation may be required."
    return "This is preliminary planning-level financial feasibility, not an appraisal, financing commitment, investment recommendation, or guaranteed return."
