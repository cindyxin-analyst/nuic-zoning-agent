from __future__ import annotations

from src.confidence.models import (
    ConfidenceAnnotatedReportPayload,
    ConfidenceLevel,
    ConfidenceResult,
    UserFacingConfidence,
)
from src.validation import ReportMode, ValidatedReportPayload
from src.confidence.config import confidence_scope_label


EXPLANATIONS = {
    ConfidenceLevel.HIGH: "The parcel, applicable zoning framework, controlling official document, and principal development standards were strongly supported by verified official sources.",
    ConfidenceLevel.MEDIUM: "The core parcel and zoning context were supported, but some regulatory details remain incomplete.",
    ConfidenceLevel.LOW: "One or more critical parcel, zoning, document, evidence, or source-conflict checks could not be verified. Development conclusions should not be treated as confirmed.",
}


def build_user_facing_confidence(result: ConfidenceResult) -> UserFacingConfidence:
    """Build a safe public view containing categorical confidence only."""
    return UserFacingConfidence(
        level=result.level,
        display_label=result.display_label,
        scope_label=confidence_scope_label(result.profile),
        explanation=EXPLANATIONS[result.level],
        strengths=list(result.strengths),
        limitations=list(result.limitations),
    )


def attach_confidence_to_report_payload(
    payload: ValidatedReportPayload,
    confidence_result: ConfidenceResult,
) -> ConfidenceAnnotatedReportPayload:
    """Attach confidence only to the Phase 11 validated report type."""
    if not isinstance(payload, ValidatedReportPayload):
        raise TypeError(
            "Final report generation requires ValidatedReportPayload; Phase 10 and raw payloads are rejected."
        )
    if not isinstance(confidence_result, ConfidenceResult):
        raise TypeError("confidence_result must be a validated ConfidenceResult.")
    if payload.report_mode is ReportMode.VALIDATION_ONLY and confidence_result.level is not ConfidenceLevel.LOW:
        raise ValueError("A validation-only report payload must have Low confidence.")
    return ConfidenceAnnotatedReportPayload(
        report_payload=payload.model_copy(deep=True),
        confidence=build_user_facing_confidence(confidence_result),
    )
