from __future__ import annotations

from pydantic import ValidationError

from src.llm.openai_structured_output import (
    LLMConfigurationError,
    LLMParsedOutputError,
    LLMRequestError,
    StructuredOutputClient,
    create_openai_client,
    resolve_openai_zoning_model,
)
from src.llm.zoning_rules_validation import (
    validate_zoning_rules_against_evidence_package,
)
from src.schemas.evidence_package import EvidencePackage
from src.schemas.zoning_rules import ZoningRules


ZONING_RULES_SYSTEM_PROMPT = """
You are a zoning feasibility analysis agent for NUIC Development.

Analyze only the supplied property context and applicable official zoning or
redevelopment-plan evidence. Return exactly one ZoningRules object.

SOURCE RESTRICTIONS
- Use only official evidence chunks in the user input. Never use memory,
  external knowledge, general zoning practice, nearby projects, or custom.
- Never invent standards, measurements, document or section names, pages, or
  chunk IDs. Historical approvals do not establish by-right zoning.
- A variance, deviation, exception, waiver, redevelopment agreement, or
  negotiated approval is not a generally permitted standard.

CLASSIFICATION
- permitted_uses means explicitly permitted by right.
- conditional_uses require conditional-use, board, special, or discretionary approval.
- bonus_based_rules require an incentive, contribution, public benefit,
  affordable-housing obligation, or other bonus condition.
- variance_dependent_rules require a variance, deviation, exception, waiver,
  or project-specific approval.
- unknown_rules cannot be classified from the evidence.
Never place conditional, bonus-based, or variance-dependent content in permitted_uses.

MISSING OR CONFLICTING INFORMATION
- Use null for an unsupported numeric field and [] for an unsupported list.
- Never infer one measurement from another or calculate building area, unit
  yield, parking totals, FAR, envelope, or development capacity.
- Preserve conflicts in uncertainties. Put ambiguous or insufficient matters
  in uncertainties and, when necessary, unknown_rules.

STORY LIMIT TIERS
- When maximum stories depend on lot area, extract every interval into
  story_limit_tiers; do not select only the interval matching the property.
- Preserve each exact lower and upper boundary and whether it is inclusive.
- Preserve the integer maximum story count and approval path for every tier.
- Do not convert inclusive boundaries, fill gaps, resolve overlaps, apply the
  subject property's lot area, choose a tier, or perform calculations.
- Use top-level max_stories only for a cap that applies to all lot sizes. A
  lot-area-dependent cap belongs in story_limit_tiers. Preserve the top-level
  cap's approval path in max_stories_approval_path; use unknown rather than
  assuming by-right when the evidence does not establish that path.
- If boundary inclusivity is unclear, record that in uncertainties; do not guess.
- The Python calculation engine, not the language model, applies lot area to tiers.

EVIDENCE RULES
- Every non-null numeric conclusion and every material list item needs evidence.
- Copy chunk_id and metadata exactly from the input chunk.
- supporting_text must be one short contiguous verbatim passage from that
  chunk: no paraphrase, joined passages, corrections, or added ellipses.
- supports must identify the exact field and list index. Merely discussing the
  same topic is not direct support.

OUTPUT RULES
- Return only one ZoningRules object containing every schema field, no extra
  fields, markdown, or outside explanation.
- Do not provide final legal, planning, engineering, or architectural approval.
- Add matters requiring professional or municipal review to uncertainties.
""".strip()


def build_zoning_rules_evidence_prompt(
    package: EvidencePackage,
) -> str:
    """Render all authoritative Phase 6 context and chunk metadata."""

    lines = [
        "<zoning_rules_request>",
        f"address: {package.address}",
        "requested_topics:",
        *[f"- {topic.value}" for topic in package.requested_topics],
        "<phase_6_evidence_prompt>",
        package.evidence_prompt,
        "</phase_6_evidence_prompt>",
    ]
    for chunk in package.chunks:
        lines.extend(
            [
                "<official_evidence_chunk>",
                f"chunk_id: {chunk.chunk_id}",
                f"document_id: {chunk.document_id}",
                f"document_title: {chunk.document_title}",
                f"section_title: {chunk.section_title or 'null'}",
                f"page_number: {chunk.page_number or 'null'}",
                "text:",
                chunk.text,
                "</official_evidence_chunk>",
            ]
        )
    lines.append("</zoning_rules_request>")
    return "\n".join(lines)


def generate_zoning_rules_from_evidence_package(
    package: EvidencePackage,
    *,
    client: StructuredOutputClient | None = None,
    model: str | None = None,
) -> ZoningRules:
    """Generate, parse, and deterministically ground strict zoning rules."""

    if not package.chunks:
        raise LLMConfigurationError(
            "EvidencePackage.chunks cannot be empty for ZoningRules generation."
        )
    evidence_prompt = build_zoning_rules_evidence_prompt(package)
    resolved_client = client or create_openai_client()
    resolved_model = resolve_openai_zoning_model(model)
    try:
        response = resolved_client.responses.parse(
            model=resolved_model,
            input=[
                {
                    "role": "system",
                    "content": ZONING_RULES_SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": evidence_prompt,
                },
            ],
            text_format=ZoningRules,
        )
    except Exception as exc:
        request_id = getattr(exc, "request_id", None)
        status_code = getattr(exc, "status_code", None)
        if not isinstance(status_code, int):
            status_code = None
        raise LLMRequestError(
            "The OpenAI ZoningRules structured-output request failed. "
            f"Error type: {type(exc).__name__}.",
            request_id=request_id,
            status_code=status_code,
            retryable=None,
        ) from exc

    parsed_rules = getattr(response, "output_parsed", None)
    response_status = getattr(response, "status", None)
    response_id = getattr(response, "id", None)
    request_id = getattr(response, "_request_id", None)
    if parsed_rules is None:
        incomplete_details = getattr(response, "incomplete_details", None)
        details = (
            f" Incomplete details: {incomplete_details!s}."
            if incomplete_details is not None
            else ""
        )
        raise LLMParsedOutputError(
            "OpenAI returned no parsed ZoningRules. "
            f"Response status: {response_status or 'unknown'}.{details}",
            request_id=str(request_id) if request_id is not None else None,
            response_id=str(response_id) if response_id is not None else None,
            retryable=False,
        )
    if not isinstance(parsed_rules, ZoningRules):
        try:
            parsed_rules = ZoningRules.model_validate(parsed_rules)
        except ValidationError as exc:
            raise LLMParsedOutputError(
                "OpenAI output_parsed could not be validated as ZoningRules.",
                request_id=str(request_id) if request_id is not None else None,
                response_id=str(response_id) if response_id is not None else None,
                retryable=False,
            ) from exc
    validate_zoning_rules_against_evidence_package(
        parsed_rules,
        package=package,
    )
    return parsed_rules
