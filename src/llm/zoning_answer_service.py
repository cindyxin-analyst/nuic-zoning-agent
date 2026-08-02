from __future__ import annotations

from src.llm.evidence_grounding_validation import (
    validate_answer_against_evidence_package,
)
from src.llm.openai_structured_output import (
    StructuredOutputClient,
    generate_structured_zoning_answer_with_metadata,
)
from src.schemas.evidence_package import EvidencePackage
from src.schemas.phase7_pipeline import (
    Phase7LLMExecution,
)
from src.schemas.structured_zoning_answer import (
    StructuredZoningAnswer,
)


_METADATA_ONLY_WARNING = (
    "Citation metadata was validated, but exact supporting_text containment "
    "was not verified."
)


def canonicalize_answer_citation_supporting_text(
    answer: StructuredZoningAnswer,
    *,
    package: EvidencePackage,
) -> StructuredZoningAnswer:
    """
    Replace each known citation's model-authored supporting_text with the
    exact authoritative text of the cited EvidenceChunk.

    The LLM remains responsible for selecting the citation chunk_id.
    Application code owns the final source text stored for provenance.

    Behavior
    --------
    Known chunk_id:
        Replace supporting_text with exact EvidenceChunk.text.

    Unknown chunk_id:
        Leave the citation unchanged so the normal validators can reject
        the unknown chunk explicitly.

    Citation metadata:
        Do not change chunk_id, document_id, document_title, section_title,
        or page_number. Those fields must still pass strict validation.

    Immutability:
        Return copied Pydantic models without mutating the input answer.
    """

    chunk_map = package.chunk_map

    normalized_findings = []

    for finding in answer.findings:
        normalized_citations = []

        for citation in finding.citations:
            chunk = chunk_map.get(
                citation.chunk_id
            )

            if chunk is None:
                normalized_citations.append(
                    citation
                )
                continue

            normalized_citations.append(
                citation.model_copy(
                    update={
                        "supporting_text": chunk.text,
                    }
                )
            )

        normalized_findings.append(
            finding.model_copy(
                update={
                    "citations": normalized_citations,
                }
            )
        )

    return answer.model_copy(
        update={
            "findings": normalized_findings,
        }
    )


def build_authoritative_evidence_prompt(
    package: EvidencePackage,
) -> str:
    """
    Build the authoritative Phase 7 prompt from one EvidencePackage.

    The control block makes the package address, requested topics, and
    allowed citation chunks authoritative even when the original Phase 6
    prompt mentions additional questions or documents.
    """

    topic_lines = "\n".join(
        f"- {topic.value}"
        for topic in package.requested_topics
    )

    chunk_lines = "\n".join(
        (
            f"- {chunk.chunk_id} | "
            f"document_id={chunk.document_id} | "
            f"document_title={chunk.document_title!r} | "
            f"page={chunk.page_number!r} | "
            f"section={chunk.section_title!r}"
        )
        for chunk in package.chunks
    )

    return (
        "AUTHORITATIVE PHASE 7 REQUEST\n"
        "================================\n"
        f"Authoritative property address: {package.address}\n\n"
        "Authoritative requested topics:\n"
        f"{topic_lines}\n\n"
        "Return exactly one finding for every authoritative requested topic.\n"
        "Do not return findings for any other topic.\n\n"
        "Use only the following authoritative chunks in citations:\n"
        f"{chunk_lines}\n\n"
        "Authoritative citation rules:\n"
        "- Use an exact chunk_id listed above.\n"
        "- Citation document_id, document_title, section_title, and "
        "page_number must match the cited chunk metadata exactly.\n"
        "- The model should provide a short exact supporting_text excerpt "
        "when possible.\n"
        "- The application will replace supporting_text with the exact "
        "authoritative text of the selected chunk before strict validation.\n"
        "- Do not invent or modify citation metadata.\n\n"
        "ORIGINAL PHASE 6 EVIDENCE PROMPT\n"
        "================================\n"
        f"{package.evidence_prompt}"
    )


def _append_warning_once(
    answer: StructuredZoningAnswer,
    warning: str,
) -> StructuredZoningAnswer:
    """
    Return a copied answer containing warning exactly once.
    """

    warnings = list(
        answer.warnings
    )

    if warning not in warnings:
        warnings.append(
            warning
        )

    return answer.model_copy(
        update={
            "warnings": warnings,
        }
    )


def generate_answer_from_evidence_package_with_metadata(
    package: EvidencePackage,
    *,
    client: StructuredOutputClient | None = None,
    model: str | None = None,
    verify_supporting_text: bool = True,
) -> tuple[
    StructuredZoningAnswer,
    Phase7LLMExecution,
]:
    """
    Generate, canonicalize, and validate one Phase 7 answer.

    Processing order
    ----------------
    1. Build the authoritative Phase 7 prompt.
    2. Request Pydantic structured output and collect safe API metadata.
    3. When strict citation validation is enabled, replace each known
       citation's supporting_text with the exact cited EvidenceChunk.text.
    4. Validate address, requested topics, chunk IDs, citation metadata,
       page numbers, and supporting-text grounding.
    5. Return both the validated answer and Phase7LLMExecution metadata.

    The model selects the evidence chunk. The application supplies the
    authoritative source text. Incorrect citation metadata is never repaired;
    it remains subject to strict grounding validation.
    """

    authoritative_prompt = build_authoritative_evidence_prompt(
        package
    )

    answer, llm_metadata = (
        generate_structured_zoning_answer_with_metadata(
            authoritative_prompt,
            allowed_chunk_ids=package.allowed_chunk_ids,
            client=client,
            model=model,
        )
    )

    if verify_supporting_text:
        answer = canonicalize_answer_citation_supporting_text(
            answer,
            package=package,
        )

        validate_answer_against_evidence_package(
            answer,
            package=package,
            verify_supporting_text=True,
        )

        return (
            answer,
            llm_metadata,
        )

    validate_answer_against_evidence_package(
        answer,
        package=package,
        verify_supporting_text=False,
    )

    return (
        _append_warning_once(
            answer,
            _METADATA_ONLY_WARNING,
        ),
        llm_metadata,
    )


def generate_answer_from_evidence_package(
    package: EvidencePackage,
    *,
    client: StructuredOutputClient | None = None,
    model: str | None = None,
    verify_supporting_text: bool = True,
) -> StructuredZoningAnswer:
    """
    Backward-compatible wrapper returning only the validated answer.
    """

    answer, _ = generate_answer_from_evidence_package_with_metadata(
        package,
        client=client,
        model=model,
        verify_supporting_text=verify_supporting_text,
    )

    return answer
