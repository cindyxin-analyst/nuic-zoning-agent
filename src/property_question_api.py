from __future__ import annotations

from fastapi import APIRouter

from src.schemas.property_question_response import (
    PropertyQuestionRequest,
    PropertyQuestionResponse,
)
from src.unified_property_question import answer_unified_property_question


router = APIRouter()


@router.post("/api/v1/property-question", response_model=PropertyQuestionResponse)
def post_property_question(
    request: PropertyQuestionRequest,
) -> PropertyQuestionResponse:
    return answer_unified_property_question(
        address=request.address,
        question=request.question,
        intent_override=request.intent_override,
        zoning_context=request.zoning_context,
    )
