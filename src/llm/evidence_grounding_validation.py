from __future__ import annotations

import re
import unicodedata
from collections import Counter

from src.schemas.evidence_package import EvidencePackage
from src.schemas.structured_zoning_answer import StructuredZoningAnswer


class EvidenceGroundingValidationError(ValueError):
    """
    Raised when an LLM answer cites evidence inaccurately.

    The answer may already be structurally valid Pydantic data while still
    containing incorrect metadata, unsupported excerpts, or incomplete
    topic coverage.
    """

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors

        message = "Evidence grounding validation failed:\n- "
        message += "\n- ".join(errors)

        super().__init__(message)


_PUNCTUATION_TRANSLATION = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201b": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u201f": '"',
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2015": "-",
        "\u2212": "-",
    }
)

_WORD_PATTERN = re.compile(
    r"[^\W_]+",
    flags=re.UNICODE,
)


def _normalize_text(value: str) -> str:
    """
    Normalize evidence text for deterministic comparison.

    This tolerates:

        - capitalization differences
        - repeated whitespace and PDF line wrapping
        - curly versus straight quotation marks
        - common PDF dash variants
        - words split across a line-ending hyphen
        - incidental spaces next to punctuation
        - Unicode compatibility characters

    It does not permit paraphrasing, reordered words, or omitted words.
    """

    normalized = unicodedata.normalize(
        "NFKC",
        value,
    )

    normalized = normalized.translate(
        _PUNCTUATION_TRANSLATION
    )

    # Remove Unicode soft hyphens inserted by some PDF extractors.
    normalized = normalized.replace(
        "\u00ad",
        "",
    )

    # Standardize physical line endings before repairing PDF wrapping.
    normalized = normalized.replace(
        "\r\n",
        "\n",
    ).replace(
        "\r",
        "\n",
    )

    # Repair a real hyphenated expression split at a PDF line boundary:
    #
    #     rights-
    #     of-way
    #
    # becomes:
    #
    #     rights-of-way
    #
    # The pattern is deliberately limited to a hyphen between word
    # characters across a physical line break.
    normalized = re.sub(
        r"(?<=\w)-[ \t]*(?:\n|\f)[ \t]*(?=\w)",
        "-",
        normalized,
    )

    # Treat all remaining PDF line wrapping as ordinary whitespace.
    normalized = re.sub(
        r"[ \t]*(?:\n|\f)[ \t]*",
        " ",
        normalized,
    )

    normalized = re.sub(
        r"\s+",
        " ",
        normalized,
    )

    # Normalize harmless extraction spaces adjacent to punctuation.
    normalized = re.sub(
        r"\s+([,.;:)\]])",
        r"\1",
        normalized,
    )

    normalized = re.sub(
        r"([(\[])\s+",
        r"\1",
        normalized,
    )

    return normalized.strip().casefold()


def _tokenize_for_evidence_match(
    value: str,
) -> list[str]:
    """
    Convert evidence text into ordered Unicode word/number tokens.

    The token fallback ignores punctuation and PDF typography differences,
    but it still requires all words and numbers to occur contiguously and
    in the same order. It therefore does not allow semantic paraphrasing.
    """

    normalized = _normalize_text(value)

    return _WORD_PATTERN.findall(normalized)


def _contains_contiguous_token_sequence(
    *,
    supporting_text: str,
    chunk_text: str,
) -> bool:
    """
    Return True when supporting-text tokens occur contiguously and in order
    within the evidence chunk.
    """

    supporting_tokens = _tokenize_for_evidence_match(
        supporting_text
    )

    chunk_tokens = _tokenize_for_evidence_match(
        chunk_text
    )

    if not supporting_tokens:
        return False

    supporting_length = len(supporting_tokens)

    if supporting_length > len(chunk_tokens):
        return False

    for start_index in range(
        len(chunk_tokens) - supporting_length + 1
    ):
        candidate_tokens = chunk_tokens[
            start_index:start_index + supporting_length
        ]

        if candidate_tokens == supporting_tokens:
            return True

    return False


def _supporting_text_is_present(
    supporting_text: str,
    chunk_text: str,
) -> bool:
    """
    Check whether one citation excerpt is grounded in one evidence chunk.

    Matching order:

        1. Normalized contiguous substring match.
        2. Conservative contiguous word/number sequence match.

    The fallback permits punctuation, dash, quotation-mark, whitespace,
    and line-hyphenation differences. It does not permit reordered text,
    omitted words, merged noncontiguous passages, or paraphrasing.
    """

    normalized_supporting_text = _normalize_text(
        supporting_text
    )

    normalized_chunk_text = _normalize_text(
        chunk_text
    )

    if not normalized_supporting_text:
        return False

    if normalized_supporting_text in normalized_chunk_text:
        return True

    return _contains_contiguous_token_sequence(
        supporting_text=supporting_text,
        chunk_text=chunk_text,
    )


def supporting_text_is_grounded(
    supporting_text: str,
    chunk_text: str,
) -> bool:
    """Public entry point for conservative PDF evidence matching."""

    return _supporting_text_is_present(
        supporting_text=supporting_text,
        chunk_text=chunk_text,
    )


def _normalize_optional_text(
    value: str | None,
) -> str | None:
    if value is None:
        return None

    return _normalize_text(value)


def validate_answer_against_evidence_package(
    answer: StructuredZoningAnswer,
    *,
    package: EvidencePackage,
    verify_supporting_text: bool = True,
) -> None:
    """
    Validate a structured zoning answer against its exact evidence package.

    This validation runs after:

        1. OpenAI structured-output parsing
        2. Pydantic schema validation
        3. Basic allowed-chunk business validation

    It verifies semantic grounding that JSON Schema alone cannot enforce.

    Parameters
    ----------
    answer:
        Parsed structured zoning answer.

    package:
        Authoritative Phase 6/7 evidence package supplied to the model.

    verify_supporting_text:
        When True, every citation excerpt must be found in the exact cited
        chunk after conservative PDF normalization. Production calls should
        normally keep this enabled. False is intended only for explicit
        metadata-only diagnostic workflows.
    """

    errors: list[str] = []

    if _normalize_text(answer.address) != _normalize_text(
        package.address
    ):
        errors.append(
            "Answer address does not match the evidence-package address: "
            f"answer={answer.address!r}, package={package.address!r}."
        )

    requested_topics = set(package.requested_topics)

    answer_topics = [
        finding.topic
        for finding in answer.findings
    ]

    answer_topic_counts = Counter(answer_topics)

    duplicate_answer_topics = sorted(
        topic.value
        for topic, count in answer_topic_counts.items()
        if count > 1
    )

    if duplicate_answer_topics:
        errors.append(
            "The answer contains duplicate findings for topics: "
            f"{duplicate_answer_topics}."
        )

    unique_answer_topics = set(answer_topics)

    missing_topics = sorted(
        topic.value
        for topic in requested_topics - unique_answer_topics
    )

    if missing_topics:
        errors.append(
            "The answer is missing requested zoning topics: "
            f"{missing_topics}."
        )

    unexpected_topics = sorted(
        topic.value
        for topic in unique_answer_topics - requested_topics
    )

    if unexpected_topics:
        errors.append(
            "The answer contains topics that were not requested: "
            f"{unexpected_topics}."
        )

    chunk_map = package.chunk_map

    for finding_index, finding in enumerate(answer.findings):
        finding_label = (
            f"findings[{finding_index}] "
            f"({finding.topic.value})"
        )

        for citation_index, citation in enumerate(
            finding.citations
        ):
            citation_label = (
                f"{finding_label}.citations[{citation_index}]"
            )

            chunk = chunk_map.get(citation.chunk_id)

            if chunk is None:
                errors.append(
                    f"{citation_label} references unknown chunk_id "
                    f"{citation.chunk_id!r}."
                )
                continue

            if citation.document_id != chunk.document_id:
                errors.append(
                    f"{citation_label} document_id does not match "
                    f"chunk {chunk.chunk_id!r}: "
                    f"citation={citation.document_id!r}, "
                    f"evidence={chunk.document_id!r}."
                )

            if _normalize_text(
                citation.document_title
            ) != _normalize_text(
                chunk.document_title
            ):
                errors.append(
                    f"{citation_label} document_title does not match "
                    f"chunk {chunk.chunk_id!r}: "
                    f"citation={citation.document_title!r}, "
                    f"evidence={chunk.document_title!r}."
                )

            if _normalize_optional_text(
                citation.section_title
            ) != _normalize_optional_text(
                chunk.section_title
            ):
                errors.append(
                    f"{citation_label} section_title does not match "
                    f"chunk {chunk.chunk_id!r}: "
                    f"citation={citation.section_title!r}, "
                    f"evidence={chunk.section_title!r}."
                )

            if citation.page_number != chunk.page_number:
                errors.append(
                    f"{citation_label} page_number does not match "
                    f"chunk {chunk.chunk_id!r}: "
                    f"citation={citation.page_number!r}, "
                    f"evidence={chunk.page_number!r}."
                )

            if not verify_supporting_text:
                continue

            if not citation.supporting_text.strip():
                errors.append(
                    f"{citation_label} supporting_text is empty."
                )
            elif not _supporting_text_is_present(
                citation.supporting_text,
                chunk.text,
            ):
                errors.append(
                    f"{citation_label} supporting_text is not present "
                    f"in chunk {chunk.chunk_id!r}. "
                    f"Returned supporting_text="
                    f"{citation.supporting_text!r}."
                )

    if errors:
        raise EvidenceGroundingValidationError(errors)
