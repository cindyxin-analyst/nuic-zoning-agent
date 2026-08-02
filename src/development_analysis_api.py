from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from src.schemas.development_analysis import (
    DevelopmentAnalysis,
    DevelopmentAnalysisRequest,
)
from src.services.development_analysis_service import generate_development_analysis


def development_analysis_endpoint(payload: dict[str, Any]) -> dict[str, Any]:
    """Framework-neutral endpoint matching the existing Phase 15 convention."""
    request = DevelopmentAnalysisRequest.model_validate(payload)
    return generate_development_analysis(request.address).model_dump(mode="json")


router = APIRouter()


@router.post("/api/v1/development-analysis", response_model=DevelopmentAnalysis)
def post_development_analysis(
    request: DevelopmentAnalysisRequest,
) -> DevelopmentAnalysis:
    return generate_development_analysis(request.address)
