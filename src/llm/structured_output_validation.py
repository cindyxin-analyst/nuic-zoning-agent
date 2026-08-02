from __future__ import annotations

from collections.abc import Collection

from src.schemas.structured_zoning_answer import (
    FindingStatus,
    StructuredZoningAnswer,
)


def deduplicate_answer_citations(
    answer: StructuredZoningAnswer,
) -> StructuredZoningAnswer:
    """
    Keep at most one citation per chunk for each finding.

    The first citation for a chunk is retained. Grounding validation
    will still verify its document metadata, page number, and excerpt.
    """

    normalized_findings = []

    for finding in answer.findings:
        citations_by_chunk_id = {}

        for citation in finding.citations:
            if citation.chunk_id not in citations_by_chunk_id:
                citations_by_chunk_id[citation.chunk_id] = citation

        normalized_findings.append(
            finding.model_copy(
                update={
                    "citations": list(
                        citations_by_chunk_id.values()
                    )
                }
            )
        )

    return answer.model_copy(
        update={
            "findings": normalized_findings,
        }
    )


class StructuredOutputValidationError(ValueError):
    """
    Raised when an LLM output is structurally valid but violates
    application-level evidence rules.
    """

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors

        message = "Structured zoning answer validation failed:\n- "
        message += "\n- ".join(errors)

        super().__init__(message)


def validate_structured_zoning_answer(
    answer: StructuredZoningAnswer,
    *,
    allowed_chunk_ids: Collection[str],
) -> None:
    """
    Validate evidence and business rules after Pydantic parsing.

    Parameters
    ----------
    answer:
        Parsed LLM structured output.

    allowed_chunk_ids:
        Chunk IDs that were actually included in the Phase 6 evidence
        package sent to the LLM.

    Raises
    ------
    StructuredOutputValidationError
        If the answer cites unavailable evidence or violates finding rules.
    """

    allowed_ids = set(allowed_chunk_ids)
    errors: list[str] = []

    if not allowed_ids:
        errors.append(
            "allowed_chunk_ids is empty; evidence citations cannot be verified."
        )

    for index, finding in enumerate(answer.findings):
        finding_label = f"findings[{index}] ({finding.topic.value})"

        cited_chunk_ids = [
            citation.chunk_id
            for citation in finding.citations
        ]

        unknown_chunk_ids = sorted(
            set(cited_chunk_ids) - allowed_ids
        )

        if unknown_chunk_ids:
            errors.append(
                f"{finding_label} cites chunks that were not supplied: "
                f"{unknown_chunk_ids}"
            )

        duplicate_chunk_ids = sorted(
            {
                chunk_id
                for chunk_id in cited_chunk_ids
                if cited_chunk_ids.count(chunk_id) > 1
            }
        )

        if duplicate_chunk_ids:
            errors.append(
                f"{finding_label} contains duplicate evidence citations: "
                f"{duplicate_chunk_ids}"
            )

        if finding.status == FindingStatus.FOUND:
            if not finding.citations:
                errors.append(
                    f"{finding_label} has status='found' but has no citations."
                )

        elif finding.status == FindingStatus.NOT_FOUND:
            if finding.citations:
                errors.append(
                    f"{finding_label} has status='not_found' but contains "
                    "evidence citations."
                )

            if finding.values:
                errors.append(
                    f"{finding_label} has status='not_found' but contains "
                    "extracted zoning values."
                )

        elif finding.status == FindingStatus.CONFLICTING:
            if len(set(cited_chunk_ids)) < 2:
                errors.append(
                    f"{finding_label} has status='conflicting' but cites "
                    "fewer than two distinct evidence chunks."
                )

        elif finding.status == FindingStatus.NOT_APPLICABLE:
            if finding.values:
                errors.append(
                    f"{finding_label} has status='not_applicable' but "
                    "contains extracted zoning values."
                )

    if errors:
        raise StructuredOutputValidationError(errors)
