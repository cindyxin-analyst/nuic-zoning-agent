from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

from src.zoning_retrieval import (
    search_chunks,
)
from src.retrieval_scope import resolve_retrieval_scope


# ============================================================
# Required zoning analysis questions
# ============================================================

REQUIRED_ZONING_CHECKS: list[dict[str, Any]] = [
    {
        "key": "permitted_uses",
        "question": "What uses are permitted?",
        "retrieval_query": (
            "permitted principal conditional accessory "
            "prohibited uses use table"
        ),
        "required_terms": [
            "permitted use",
            "permitted principal",
            "principal permitted",
            "principal use",
            "conditional use",
            "accessory use",
            "prohibited use",
        ],
        "boost_terms": [
            "use table",
            "principal",
            "conditional",
            "accessory",
            "prohibited",
        ],
    },
    {
        "key": "maximum_height",
        "question": (
            "What is the maximum building height?"
        ),
        "retrieval_query": (
            "maximum building height height requirement "
            "feet stories"
        ),
        "required_terms": [
            "building height",
            "maximum height",
            "height requirement",
            "density and height",
        ],
        "boost_terms": [
            "maximum",
            "feet",
            "foot",
            "stories",
            "story",
        ],
    },
    {
    "key": "maximum_stories",
    "question": (
        "What is the maximum story count?"
    ),
    "retrieval_query": (
        "maximum stories story count "
        "number of stories floors"
    ),
    "required_terms": [
        "maximum stories",
        "number of stories",
        "story count",
        "stories",
    ],
    "boost_terms": [
        "maximum",
        "height",
        "floors",
    ],
    "preferred_sections": (
        "density and height requirements",
        "height and bulk requirements",
        "bulk standards",
    ),
    "forbidden_sections": (
        "automobile parking",
        "parking design standards",
    ),
    "require_preferred_section": True,
},
    {
        "key": "building_coverage",
        "question": (
            "What is the maximum building coverage?"
        ),
        "retrieval_query": (
            "maximum building coverage lot coverage "
            "impervious coverage percentage"
        ),
        "required_terms": [
            "building coverage",
            "lot coverage",
            "impervious coverage",
        ],
        "boost_terms": [
            "maximum",
            "percentage",
            "percent",
            "%",
        ],
    },
    {
        "key": "setbacks",
        "question": "What setbacks apply?",
        "retrieval_query": (
            "front side rear setback yard build-to line"
        ),
        "required_terms": [
            "setback",
            "front yard",
            "rear yard",
            "side yard",
            "build-to line",
            "build to line",
        ],
        "boost_terms": [
            "minimum",
            "feet",
            "foot",
            "yard",
        ],
    },
    {
        "key": "parking",
        "question": (
            "What parking requirements apply?"
        ),
        "retrieval_query": (
            "off-street parking required spaces "
            "parking ratio loading bicycle parking"
        ),
        "required_terms": [
            "parking requirement",
            "automobile parking",
            "off-street parking",
            "off street parking",
            "parking spaces",
            "parking space",
        ],
        "boost_terms": [
            "required",
            "ratio",
            "loading",
            "bicycle parking",
        ],
    },
    {
        "key": "lot_size_thresholds",
        "question": (
            "Are there lot-size thresholds?"
        ),
        "retrieval_query": (
            "minimum lot area lot size lot width "
            "lot depth threshold"
        ),
        "required_terms": [
            "lot area",
            "lot size",
            "minimum lot",
            "lot width",
            "lot depth",
        ],
        "boost_terms": [
            "minimum",
            "square feet",
            "dimension",
            "dimensions",
        ],
    },
    {
    "key": "frontage",
    "question": (
        "Are there frontage requirements?"
    ),
    "retrieval_query": (
        "minimum frontage street frontage "
        "lot frontage lot width"
    ),
    "required_terms": [
        "frontage",
        "street frontage",
        "lot frontage",
        "lot width",
    ],
    "boost_terms": [
        "minimum",
        "street",
        "feet",
    ],
    "preferred_sections": (
        "lot size and dimension requirements",
        "bulk standards",
        "height and bulk requirements",
    ),
    "forbidden_sections": (
        "signage",
        "automobile parking",
        "parking design standards",
    ),
    "require_preferred_section": True,
},
    {
        "key": "affordable_housing",
        "question": (
            "Are there affordable housing requirements?"
        ),
        "retrieval_query": (
            "affordable housing inclusionary units "
            "set-aside affordability requirement"
        ),
        "required_terms": [
            "affordable housing",
            "affordable units",
            "affordability requirement",
            "affordable residential",
            "inclusionary housing",
        ],
        "boost_terms": [
            "set-aside",
            "set aside",
            "percentage",
            "units",
            "inclusionary",
        ],
    },
    {
        "key": "bonuses_exceptions",
        "question": (
            "Are bonuses or exceptions available?"
        ),
        "retrieval_query": (
            "bonus density height exception waiver "
            "deviation incentive"
        ),
        "required_terms": [
            "bonus",
            "exception",
            "waiver",
            "deviation",
            "incentive",
        ],
        "boost_terms": [
            "density",
            "height",
            "additional",
            "special condition",
        ],
    },
]

TOPIC_SECTION_RULES: dict[
    str,
    dict[str, Any],
] = {
    "permitted_uses": {
        "preferred_sections": (
            "permitted uses",
            "principal permitted uses",
            "conditional uses",
            "accessory uses",
            "prohibited uses",
        ),
        "forbidden_sections": (
            "density and height",
            "automobile parking",
            "parking design",
            "signage",
            "affordable housing",
        ),
        "require_preferred_section": True,
        "top_k": 3,
    },

    "maximum_height": {
        "preferred_sections": (
            "density and height requirements",
            "height and bulk requirements",
            "bulk standards",
        ),
        "forbidden_sections": (
            "automobile parking",
            "parking design",
            "signage",
            "affordable housing",
            "permitted uses",
            "prohibited uses",
        ),
        "require_preferred_section": True,
        "top_k": 2,
    },

    "maximum_stories": {
        "preferred_sections": (
            "density and height requirements",
            "height and bulk requirements",
            "bulk standards",
        ),
        "forbidden_sections": (
            "automobile parking",
            "parking design",
            "signage",
            "affordable housing",
            "permitted uses",
            "prohibited uses",
        ),
        "require_preferred_section": True,
        "top_k": 2,
    },

    "building_coverage": {
        "preferred_sections": (
            "height and bulk requirements",
            "bulk standards",
            "density and height requirements",
        ),
        "forbidden_sections": (
            "boundary map",
            "automobile parking",
            "parking design",
            "signage",
            "affordable housing",
        ),
        "require_preferred_section": True,
        "top_k": 2,
    },

    "setbacks": {
        "preferred_sections": (
            "height and bulk requirements",
            "bulk standards",
            "density and height requirements",
            "lot size and dimension requirements",
        ),
        "forbidden_sections": (
            "affordable housing",
            "automobile parking",
            "parking design",
            "signage",
            "permitted uses",
            "prohibited uses",
        ),
        "require_preferred_section": True,
        "top_k": 2,
    },

    "parking": {
        "preferred_sections": (
            "automobile parking requirements",
            "parking requirements",
            "parking design standards",
        ),
        "forbidden_sections": (
            "density and height",
            "affordable housing",
            "signage",
            "permitted uses",
            "prohibited uses",
        ),
        "require_preferred_section": True,
        "top_k": 3,
    },

    "lot_size_thresholds": {
        "preferred_sections": (
            "lot size and dimension requirements",
            "bulk standards",
            "height and bulk requirements",
        ),
        "forbidden_sections": (
            "automobile parking",
            "parking design",
            "signage",
            "affordable housing",
            "prohibited uses",
        ),
        "require_preferred_section": True,
        "top_k": 2,
    },

    "frontage": {
        "preferred_sections": (
            "lot size and dimension requirements",
            "bulk standards",
            "height and bulk requirements",
        ),
        "forbidden_sections": (
            "prohibited uses",
            "permitted uses",
            "signage",
            "automobile parking",
            "parking design",
            "affordable housing",
        ),
        "require_preferred_section": True,
        "top_k": 2,
    },

    "affordable_housing": {
        "preferred_sections": (
            "affordable housing requirements",
            "affordable housing",
        ),
        "forbidden_sections": (
            "automobile parking",
            "parking design",
            "signage",
            "prohibited uses",
        ),
        "require_preferred_section": True,
        "top_k": 2,
    },

    "bonuses_exceptions": {
        "preferred_sections": (
            "bonus",
            "exceptions",
            "density and height requirements",
            "height and bulk requirements",
            "general requirements",
        ),
        "forbidden_sections": (
            "boundary map",
            "automobile parking",
            "parking design",
            "signage",
            "affordable housing",
            "prohibited uses",
        ),
        "require_preferred_section": True,
        "top_k": 2,
    },
}

# Sections that should normally not be treated as substantive
# evidence for development standards.
EXCLUDED_SECTION_PREFIXES: tuple[str, ...] = (
    "map ",
    "boundary map",
    "table of contents",
    "appendix map",
    "figure ",
)


# ============================================================
# General helpers
# ============================================================

def _normalize_text(
    value: Any,
) -> str:
    """
    Normalize text for keyword matching.
    """
    if value is None:
        return ""

    normalized = str(value).casefold()

    normalized = normalized.replace(
        "–",
        "-",
    ).replace(
        "—",
        "-",
    )

    normalized = re.sub(
        r"\s+",
        " ",
        normalized,
    )

    return normalized.strip()


def decompose_zoning_question(
    user_question: str,
) -> list[dict[str, Any]]:
    """
    Return all mandatory zoning checks.

    The user's original question is retained for final
    synthesis, but it does not replace any required check.
    """
    checks = deepcopy(
        REQUIRED_ZONING_CHECKS
    )

    for check in checks:
        check["original_user_question"] = (
            user_question
        )

    return checks


def _document_ids(
    documents: list[dict[str, Any]],
) -> list[str]:
    """
    Extract valid document IDs while preserving order.
    """
    document_ids: list[str] = []

    for document in documents:
        document_id = document.get(
            "document_id"
        )

        if (
            document_id
            and document_id not in document_ids
        ):
            document_ids.append(
                str(document_id)
            )

    return document_ids


def _term_matches(
    value: str,
    terms: list[str],
) -> int:
    """
    Count how many search terms appear in the value.

    Terms use OR semantics during filtering:
    matching any one required term is sufficient.
    """
    lowered_value = str(value).casefold()

    return sum(
        1
        for term in terms
        if str(term).casefold() in lowered_value
    )


def _section_is_excluded(
    section: str,
) -> bool:
    """
    Reject obvious map and non-regulatory sections.
    """
    normalized_section = _normalize_text(
        section
    )

    if not normalized_section:
        return False

    if any(
        normalized_section.startswith(prefix)
        for prefix in EXCLUDED_SECTION_PREFIXES
    ):
        return True

    # A very long "section" is probably a body sentence
    # incorrectly detected as a heading.
    if len(normalized_section.split()) > 16:
        return True

    return False


# ============================================================
# Evidence scoring and filtering
# ============================================================

def keyword_match_score(
    evidence: dict[str, Any],
    required_terms: list[str],
    boost_terms: list[str],
) -> int:
    """
    Calculate a simple relevance score.

    Required-term matches in the section title receive the
    highest weight. Matches in the chunk body also count.
    Boost terms improve ranking but are not mandatory.
    """
    section = str(
        evidence.get(
            "section",
            "",
        )
    )

    text = str(
        evidence.get(
            "text",
            "",
        )
    )

    section_required_matches = _term_matches(
        section,
        required_terms,
    )

    text_required_matches = _term_matches(
        text,
        required_terms,
    )

    section_boost_matches = _term_matches(
        section,
        boost_terms,
    )

    text_boost_matches = _term_matches(
        text,
        boost_terms,
    )

    return (
        section_required_matches * 5
        + text_required_matches * 3
        + section_boost_matches * 2
        + text_boost_matches
    )

def _normalize_section_text(
    value: str,
) -> str:
    """
    Normalize a section title for substring matching.
    """
    return " ".join(
        value.strip().casefold().split()
    )


def _matches_section_patterns(
    section: str,
    patterns: tuple[str, ...],
) -> bool:
    """
    Return True when the normalized section title contains
    at least one of the supplied section patterns.
    """
    normalized_section = (
        _normalize_section_text(section)
    )

    for pattern in patterns:
        normalized_pattern = (
            _normalize_section_text(pattern)
        )

        if (
            normalized_pattern
            and normalized_pattern
            in normalized_section
        ):
            return True

    return False

def filter_and_rank_evidence(
    candidates: list[dict[str, Any]],
    required_terms: list[str],
    boost_terms: list[str],
    preferred_sections: tuple[str, ...] = (),
    forbidden_sections: tuple[str, ...] = (),
    require_preferred_section: bool = False,
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """
    Filter and rerank retrieved zoning chunks.

    Rules:

    1. Exclude map and table-of-contents sections.
    2. Exclude explicitly forbidden sections.
    3. Optionally require a preferred section.
    4. Require at least one question-specific anchor term.
    5. Boost chunks whose section matches a preferred section.
    6. Return between zero and top_k chunks.

    Returning zero relevant chunks is safer than filling the
    result set with unrelated evidence.
    """
    if (
        require_preferred_section
        and not preferred_sections
    ):
        raise ValueError(
            "require_preferred_section=True requires "
            "at least one preferred section."
        )

    filtered: list[dict[str, Any]] = []
    seen_chunk_ids: set[str] = set()

    for candidate in candidates:
        chunk_id = str(
            candidate.get(
                "chunk_id",
                "",
            )
        )

        if (
            chunk_id
            and chunk_id in seen_chunk_ids
        ):
            continue

        section = str(
            candidate.get(
                "section",
                "",
            )
        ).strip()

        lowered_section = (
            section.casefold()
        )

        # Reject maps and other known irrelevant sections.
        if any(
            lowered_section.startswith(prefix)
            for prefix in EXCLUDED_SECTION_PREFIXES
        ):
            continue

        # Reject sections that are explicitly unsuitable
        # for the current zoning question.
        forbidden_match = (
            _matches_section_patterns(
                section=section,
                patterns=forbidden_sections,
            )
        )

        if forbidden_match:
            continue

        preferred_match = (
            _matches_section_patterns(
                section=section,
                patterns=preferred_sections,
            )
        )

        if (
            require_preferred_section
            and not preferred_match
        ):
            continue

        combined_text = (
            f"{section}\n"
            f"{candidate.get('text', '')}"
        )

        required_match_count = (
            _term_matches(
                combined_text,
                required_terms,
            )
        )

        # A result must contain at least one anchor term.
        if required_match_count < 1:
            continue

        result = dict(candidate)

        score = keyword_match_score(
            evidence=result,
            required_terms=required_terms,
            boost_terms=boost_terms,
        )

        # Strongly favor the correct regulatory section.
        if preferred_match:
            score += 20

        result["keyword_match_score"] = score
        result["preferred_section_match"] = (
            preferred_match
        )

        filtered.append(result)

        if chunk_id:
            seen_chunk_ids.add(chunk_id)

    # Larger keyword score is better.
    # Smaller SQLite BM25 score is better.
    filtered.sort(
        key=lambda result: (
            -int(bool(result.get("zone_match"))),
            -int(
                result.get(
                    "keyword_match_score",
                    0,
                )
            ),
            float(
                result.get(
                    "retrieval_score",
                    0,
                )
            ),
        )
    )

    return filtered[:top_k]

def _contains_any_phrase(
    value: str,
    phrases: tuple[str, ...],
) -> bool:
    lowered = value.casefold()

    return any(
        phrase.casefold() in lowered
        for phrase in phrases
    )



# ============================================================
# Retrieval helpers
# ============================================================
def _retrieve_role_evidence(
    query: str,
    document_ids: list[str],
    required_terms: list[str],
    boost_terms: list[str],
    source_role: str,
    zone_name: str | None,
    final_top_k: int,
    preferred_sections: tuple[str, ...] = (),
    forbidden_sections: tuple[str, ...] = (),
    require_preferred_section: bool = False,
    allowed_section_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    if not document_ids:
        return []

    # Retrieve a larger candidate pool first, then filter.
    candidates = search_chunks(
        query=query,
        allowed_document_ids=document_ids,
        top_k=12,
        zone_name=zone_name,
        allowed_section_ids=allowed_section_ids,
    )

    evidence = filter_and_rank_evidence(
        candidates=candidates,
        required_terms=required_terms,
        boost_terms=boost_terms,
        preferred_sections=preferred_sections,
        forbidden_sections=forbidden_sections,
        require_preferred_section=(
            require_preferred_section
        ),
        top_k=final_top_k,
    )

    for result in evidence:
        result["source_role"] = (
            source_role
        )

    return evidence
# ============================================================
# Main question-decomposition retrieval function
# ============================================================

def retrieve_question_bundle(
    user_question: str,
    document_package: dict[str, Any],
    zone_name: str | None = None,
) -> dict[str, Any]:
    """
    Decompose a broad zoning question into mandatory checks
    and retrieve evidence separately from:

    1. Controlling amendments
    2. The primary zoning document
    3. Supplemental documents

    The function may return fewer than the requested number
    of chunks when the remaining candidates are irrelevant.
    """

    # ---------------------------------------------------------
    # Validate and read the primary document
    # ---------------------------------------------------------
    primary_document = document_package.get(
        "primary_document"
    )

    if not primary_document:
        raise ValueError(
            "document_package does not contain "
            "'primary_document'."
        )

    primary_document_id = primary_document.get(
        "document_id"
    )

    if not primary_document_id:
        raise ValueError(
            "The primary document does not contain "
            "'document_id'."
        )

    primary_ids = [
        primary_document_id
    ]

    # ---------------------------------------------------------
    # Read supplemental document IDs
    # ---------------------------------------------------------
    supplemental_documents = document_package.get(
        "supplemental_documents",
        [],
    )

    supplemental_ids = _document_ids(
        supplemental_documents
    )
    document_priorities = {
        str(document.get("document_id")): document.get("priority")
        for document in [
            primary_document,
            *supplemental_documents,
            *document_package.get("amendments", []),
        ]
        if document.get("document_id")
    }

    # ---------------------------------------------------------
    # Separate controlling amendments from amendments that
    # are only shown as warnings.
    # ---------------------------------------------------------
    controlling_amendments: list[
        dict[str, Any]
    ] = []

    review_only_amendments: list[
        dict[str, Any]
    ] = []

    for amendment in document_package.get(
        "amendments",
        [],
    ):
        is_active = (
            amendment.get("status")
            == "active"
        )

        is_adopted = (
            amendment.get("legal_status")
            == "adopted"
        )

        apply_separately = amendment.get(
            "apply_separately"
        )

        incorporated_into_primary = amendment.get(
            "incorporated_into_primary"
        )

        # An amendment is searched as controlling evidence only
        # when it is active, adopted, and not already fully
        # incorporated into the current primary document.
        should_apply_as_controlling = (
            is_active
            and is_adopted
            and amendment.get("amendment_relationship_status") == "verified"
            and bool(amendment.get("amends_document_id"))
            and apply_separately is not False
            and incorporated_into_primary is not True
        )

        if should_apply_as_controlling:
            controlling_amendments.append(
                amendment
            )
        else:
            review_only_amendments.append(
                amendment
            )

    amendment_ids = _document_ids(
        controlling_amendments
    )

    # ---------------------------------------------------------
    # Build context from the applicable zone and any registered
    # section hints.
    # ---------------------------------------------------------
    section_hints = primary_document.get(
        "applicable_sections",
        [],
    )

    if not isinstance(
        section_hints,
        list,
    ):
        section_hints = [
            str(section_hints)
        ]

    primary_context_parts = [
        zone_name or "",
        *[
            str(section)
            for section in section_hints
            if section
        ],
    ]

    primary_context = " ".join(
        part.strip()
        for part in primary_context_parts
        if part
        and part.strip()
    )

    # ---------------------------------------------------------
    # Run one retrieval process for each mandatory zoning check.
    # ---------------------------------------------------------
    checks_output: list[
        dict[str, Any]
    ] = []

    zoning_checks = decompose_zoning_question(
        user_question
    )

    for check in zoning_checks:
        check_key = check["key"]
        check_question = check["question"]
        base_query = check["retrieval_query"]
        primary_scope = resolve_retrieval_scope(
            document_id=str(primary_document_id),
            context_name=zone_name,
            question_category=check_key,
        )

        required_terms = check.get(
            "required_terms",
            [],
        )

        boost_terms = check.get(
            "boost_terms",
            [],
        )

        # The primary query includes the applicable zone and
        # registered section hints.
        primary_query = " ".join(
            value
            for value in [
                base_query,
                primary_context,
            ]
            if value
        )

        # Amendments receive the primary document title and zone
        # as additional search context.
        amendment_query = " ".join(
            value
            for value in [
                base_query,
                primary_document.get(
                    "document_title",
                    "",
                ),
                zone_name or "",
            ]
            if value
        )

        # -----------------------------------------------------
        # 1. Controlling amendments
        # -----------------------------------------------------
        amendment_evidence = (
            _retrieve_role_evidence(
                query=amendment_query,
                document_ids=amendment_ids,
                required_terms=required_terms,
                boost_terms=boost_terms,
                source_role=(
                    "controlling_amendment"
                ),
                zone_name=zone_name,
                final_top_k=2,
            )
        )

        # -----------------------------------------------------
        # 2. Primary redevelopment plan or base zoning document
        # -----------------------------------------------------
        primary_evidence = (
    _retrieve_role_evidence(
        query=primary_query,
        document_ids=primary_ids,
        required_terms=check[
            "required_terms"
        ],
        boost_terms=check[
            "boost_terms"
        ],
        source_role=(
            "primary_document"
        ),
        zone_name=zone_name,
        final_top_k=3,
        preferred_sections=tuple(
            check.get(
                "preferred_sections",
                (),
            )
        ),
        forbidden_sections=tuple(
            check.get(
                "forbidden_sections",
                (),
            )
        ),
        require_preferred_section=bool(
            check.get(
                "require_preferred_section",
                False,
            )
        ),
        allowed_section_ids=primary_scope.allowed_section_ids,
    )
)

        # -----------------------------------------------------
        # 3. Supplemental documents
        #
        # Supplemental documents such as the Jersey City LDO
        # normally do not use the redevelopment plan's zone
        # names, so zone_name is intentionally not applied.
        # -----------------------------------------------------
        supplemental_evidence = (
            _retrieve_role_evidence(
                query=base_query,
                document_ids=supplemental_ids,
                required_terms=check[
                    "required_terms"
                ],
                boost_terms=check[
                    "boost_terms"
                ],
                source_role=(
                    "supplemental_document"
                ),
                zone_name=None,
                final_top_k=2,
            )
        )

        # -----------------------------------------------------
        # Combine results in legal-priority order and remove
        # duplicate chunk IDs.
        # -----------------------------------------------------
        combined_evidence = [
            *amendment_evidence,
            *primary_evidence,
            *supplemental_evidence,
        ]

        deduplicated_evidence: list[
            dict[str, Any]
        ] = []

        seen_chunk_ids: set[str] = set()

        for evidence in combined_evidence:
            evidence = dict(evidence)
            evidence["document_priority"] = document_priorities.get(
                str(evidence.get("document_id"))
            )
            chunk_id = str(
                evidence.get(
                    "chunk_id",
                    "",
                )
            )

            if (
                chunk_id
                and chunk_id in seen_chunk_ids
            ):
                continue

            deduplicated_evidence.append(
                evidence
            )

            if chunk_id:
                seen_chunk_ids.add(
                    chunk_id
                )

        checks_output.append(
            {
                "key": check_key,
                "question": check_question,
                "retrieval_query": base_query,
                "required_terms": (
                    required_terms
                ),
                "evidence_count": len(
                    deduplicated_evidence
                ),
                "evidence": (
                    deduplicated_evidence
                ),
                "requested_zone": zone_name,
                "question_category": check_key,
                "allowed_section_ids": primary_scope.allowed_section_ids,
                "matched_section_ids": list(dict.fromkeys(
                    str(item.get("section_id"))
                    for item in deduplicated_evidence
                    if item.get("section_id")
                )),
                "scope_fallback_used": primary_scope.scope_fallback_used,
                "scope_diagnostics": primary_scope.scope_diagnostics,
            }
        )

    # ---------------------------------------------------------
    # Build warnings
    # ---------------------------------------------------------
    warnings: list[
        dict[str, Any]
    ] = []

    for amendment in review_only_amendments:
        legal_status = amendment.get(
            "legal_status"
        )

        incorporated = amendment.get(
            "incorporated_into_primary"
        )

        if incorporated is True:
            message = (
                "This amendment was not searched "
                "separately because it is marked as "
                "incorporated into the primary document."
            )
        else:
            message = (
                "This amendment was not treated as "
                "controlling evidence."
            )

        warnings.append(
            {
                "type": (
                    "non_controlling_amendment"
                ),
                "document_id": amendment.get(
                    "document_id"
                ),
                "document_title": amendment.get(
                    "document_title"
                ),
                "status": amendment.get(
                    "status"
                ),
                "legal_status": legal_status,
                "incorporated_into_primary": (
                    incorporated
                ),
                "message": message,
            }
        )

    if supplemental_ids:
        warnings.append(
            {
                "type": (
                    "supplemental_document_notice"
                ),
                "document_ids": (
                    supplemental_ids
                ),
                "message": (
                    "Supplemental documents are searched "
                    "separately and must not override the "
                    "primary document unless the governing "
                    "documents explicitly require it."
                ),
            }
        )

    # ---------------------------------------------------------
    # Final evidence bundle
    # ---------------------------------------------------------
    return {
        "user_question": user_question,
        "zone_name": zone_name,
        "primary_document_id": (
            primary_document_id
        ),
        "primary_document_title": (
            primary_document.get(
                "document_title"
            )
        ),
        "controlling_amendment_ids": (
            amendment_ids
        ),
        "supplemental_document_ids": (
            supplemental_ids
        ),
        "applicable_document_ids": list(
            document_package.get(
                "applicable_document_ids",
                [primary_document_id, *amendment_ids, *supplemental_ids],
            )
        ),
        "unavailable_for_text_retrieval": list(
            document_package.get("unavailable_for_text_retrieval", [])
        ),
        "checks": checks_output,
        "warnings": warnings,
    }
