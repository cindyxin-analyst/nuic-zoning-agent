from __future__ import annotations
from collections import Counter

import hashlib
import json
import re
import statistics
from pathlib import Path
from typing import Any
from src.zoning_scope import (
    normalize_zone_scope,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

CHUNKS_DIR = (
    PROJECT_ROOT
    / "storage"
    / "chunks"
)


# ---------------------------------------------------------------------
# Heading detection patterns
# ---------------------------------------------------------------------

HEADING_PATTERNS = (
    re.compile(
        r"^(ARTICLE|CHAPTER|PART)\s+[A-Z0-9IVXLC]+",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(SECTION|§)\s*[A-Z0-9.\-]+",
        re.IGNORECASE,
    ),
)


# Examples rejected as headings:
#
# 15 feet
# 80%
# 5 stories
# 2.5 acres
#
MEASUREMENT_ONLY_PATTERN = re.compile(
    r"""
    ^\s*
    \$?
    \d+(?:\.\d+)?
    \s*
    (?:
        % |
        feet | foot | ft |
        inches | inch | in |
        stories | story |
        floors? |
        acres? |
        square\s+feet |
        sq\.?\s*ft\.?
    )
    [.:;]?
    \s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)


# Examples rejected as headings:
#
# IX)
# IV.
# V
#
ROMAN_NUMERAL_ONLY_PATTERN = re.compile(
    r"^\s*[IVXLCDM]+[.)]?\s*$",
    re.IGNORECASE,
)


# Removes:
#
# 7)
# C)
# IV.
#
NUMBERING_PREFIX_PATTERN = re.compile(
    r"""
    ^\s*
    (?:
        \d+ |
        [A-Z] |
        [IVXLCDM]+
    )
    [.)]
    \s*
    """,
    re.IGNORECASE | re.VERBOSE,
)


# Supports:
#
# ZONE 1
# ZONE 1 - NEIGHBORHOOD MIXED USE
# Zone 3: Commercial Center
#
ZONE_HEADING_PATTERN = re.compile(
    r"""
    ^ZONE
    \s+
    [A-Z0-9.\-]+
    (?:
        \s*
        [-–—:]
        \s*
        .+
    )?
    $
    """,
    re.IGNORECASE | re.VERBOSE,
)


# Sentence-like text should normally not become a section heading.
SENTENCE_VERB_PATTERN = re.compile(
    r"""
    \b(
        is |
        are |
        was |
        were |
        be |
        been |
        shall |
        must |
        will |
        may |
        provides? |
        requires? |
        complies? |
        contains? |
        includes? |
        have |
        has |
        allow(?:s|ed)? |
        prohibit(?:s|ed)? |
        apply |
        applies
    )\b
    """,
    re.IGNORECASE | re.VERBOSE,
)


PAGE_NUMBER_PATTERN = re.compile(
    r"^\s*(?:page\s+)?\d+\s*$",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------
# Known zoning headings
# ---------------------------------------------------------------------

KNOWN_SECTION_HEADINGS = {
    "purpose": "Purpose",
    "definitions": "Definitions",

    "permitted uses": "Permitted Uses",
    "principal permitted uses": (
        "Principal Permitted Uses"
    ),
    "permitted principal uses": (
        "Permitted Principal Uses"
    ),
    "conditional uses": "Conditional Uses",
    "accessory uses": "Accessory Uses",
    "prohibited uses": "Prohibited Uses",

    "bulk standards": "Bulk Standards",
    "height and bulk requirements": (
        "Height and Bulk Requirements"
    ),
    "density and height requirements": (
        "Density and Height Requirements"
    ),
    "lot size and dimension requirements": (
        "Lot Size and Dimension Requirements"
    ),

    "automobile parking requirements": (
        "Automobile Parking Requirements"
    ),
    "parking requirements": (
        "Parking Requirements"
    ),
    "parking design standards": (
        "Parking Design Standards"
    ),

    "affordable housing requirements": (
        "Affordable Housing Requirements"
    ),

    "design standards": "Design Standards",
    "general requirements": "General Requirements",
    "development standards": (
        "Development Standards"
    ),
    "signage requirements": (
        "Signage Requirements"
    ),
    "loading requirements": (
        "Loading Requirements"
    ),
    "landscaping requirements": (
        "Landscaping Requirements"
    ),
}


# These headings are treated as document-wide sections rather than
# sections belonging to the previously encountered zone.
GLOBAL_SECTION_HEADINGS = {
    "purpose",
    "definitions",
    "parking design standards",
    "affordable housing requirements",
    "design standards",
    "general requirements",
}


class SectionChunkingError(Exception):
    """Raised when extracted PDF content cannot be chunked."""


# ---------------------------------------------------------------------
# Path and text helpers
# ---------------------------------------------------------------------

def _resolve_project_path(
    path_value: str | Path,
) -> Path:
    path = Path(path_value)

    if path.is_absolute():
        return path

    return PROJECT_ROOT / path


def _body_font_size(
    pages: list[dict[str, Any]],
) -> float:
    """
    Estimate the normal body-text font size from longer text lines.
    """
    candidate_sizes: list[float] = []

    for page in pages:
        for item in page.get(
            "items",
            [],
        ):
            if item.get("kind") != "line":
                continue

            text = str(
                item.get(
                    "text",
                    "",
                )
            ).strip()

            if len(text) < 30:
                continue

            size = float(
                item.get(
                    "font_size",
                    0,
                )
            )

            if size > 0:
                candidate_sizes.append(
                    size
                )

    if not candidate_sizes:
        return 10.0

    return float(
        statistics.median(
            candidate_sizes
        )
    )


def _uppercase_ratio(
    text: str,
) -> float:
    letters = [
        character
        for character in text
        if character.isalpha()
    ]

    if not letters:
        return 0.0

    uppercase_count = sum(
        character.isupper()
        for character in letters
    )

    return (
        uppercase_count
        / len(letters)
    )


def strip_numbering_prefix(
    text: str,
) -> str:
    """
    Convert headings such as:

        7) Lot Size and Dimension Requirements
        C) Affordable Housing Requirements
        IV. Design Standards

    into:

        Lot Size and Dimension Requirements
        Affordable Housing Requirements
        Design Standards
    """
    cleaned = NUMBERING_PREFIX_PATTERN.sub(
        "",
        text.strip(),
        count=1,
    )

    cleaned = re.sub(
        r"\s+",
        " ",
        cleaned,
    )

    return cleaned.strip()

def normalize_repeated_line(
    text: str,
) -> str:
    """
    Normalize short lines for repeated header/footer detection.
    """
    normalized = text.strip().casefold()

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

    return normalized


def detect_running_headers_and_footers(
    pages: list[dict[str, Any]],
) -> set[str]:
    """
    Detect short lines repeated near the top or bottom of
    several pages.

    Examples:
        JACKSON HILL
        REDEVELOPMENT PLAN
        page numbers

    These lines should not become section headings or
    regulatory evidence.
    """
    occurrence_count: Counter[str] = Counter()

    for page in pages:
        page_height = float(
            page.get(
                "height",
                0,
            )
        )

        lines_seen_on_page: set[str] = set()

        for item in page.get(
            "items",
            [],
        ):
            if item.get("kind") != "line":
                continue

            text = str(
                item.get(
                    "text",
                    "",
                )
            ).strip()

            if not text:
                continue

            # Running headers are generally short.
            if len(text.split()) > 8:
                continue

            bbox = item.get(
                "bbox",
                [0, 0, 0, 0],
            )

            if len(bbox) < 4:
                continue

            y_start = float(bbox[1])
            y_end = float(bbox[3])

            if page_height <= 0:
                continue

            near_top = (
                y_start
                <= page_height * 0.14
            )

            near_bottom = (
                y_end
                >= page_height * 0.88
            )

            if not (
                near_top
                or near_bottom
            ):
                continue

            normalized = normalize_repeated_line(
                text
            )

            if normalized:
                lines_seen_on_page.add(
                    normalized
                )

        occurrence_count.update(
            lines_seen_on_page
        )

    # 至少出现在 3 页，或者约 20% 的页面。
    minimum_pages = max(
        3,
        round(len(pages) * 0.20),
    )

    return {
        normalized
        for normalized, count
        in occurrence_count.items()
        if count >= minimum_pages
    }

# ---------------------------------------------------------------------
# Zone and section-heading helpers
# ---------------------------------------------------------------------

def is_zone_heading(
    text: str,
) -> bool:
    cleaned = strip_numbering_prefix(
        text
    )

    return bool(
        ZONE_HEADING_PATTERN.fullmatch(
            cleaned
        )
    )


def clean_zone_heading(
    text: str,
) -> str:
    cleaned = strip_numbering_prefix(
        text
    )

    cleaned = cleaned.replace(
        "–",
        "-",
    ).replace(
        "—",
        "-",
    )

    return re.sub(
        r"\s+",
        " ",
        cleaned,
    ).strip()


def match_known_heading(
    text: str,
) -> tuple[str | None, str | None]:
    """
    Match a known zoning heading.

    Supports headings that share a line with body text.

    Example:

        C) Affordable Housing Requirements:
        Developers shall provide affordable units.

    returns:

        (
            "Affordable Housing Requirements",
            "Developers shall provide affordable units."
        )
    """
    cleaned = strip_numbering_prefix(
        text
    )

    lowered = cleaned.casefold()

    for key, display_name in sorted(
        KNOWN_SECTION_HEADINGS.items(),
        key=lambda item: len(
            item[0]
        ),
        reverse=True,
    ):
        if lowered in {
            key,
            f"{key}:",
        }:
            return (
                display_name,
                None,
            )

        heading_prefix = (
            f"{key}:"
        )

        if lowered.startswith(
            heading_prefix
        ):
            remainder = cleaned[
                len(heading_prefix):
            ].strip()

            return (
                display_name,
                remainder or None,
            )

    return (
        None,
        None,
    )


def detect_heading_level(
    item: dict[str, Any],
    body_font_size: float,
) -> int | None:
    """
    Strict heading detection for zoning documents.

    Returns:
        1: top-level heading
        2: subsection heading
        None: body text

    Deliberately rejects:
        - table objects
        - measurements such as "15 feet"
        - isolated numbering such as "IX)"
        - page numbers
        - long sentences
        - lowercase body text
        - sentence-like text such as "complies with..."
    """
    if item.get("kind") != "line":
        return None

    original_text = str(
        item.get(
            "text",
            "",
        )
    ).strip()

    if not original_text:
        return None

    if PAGE_NUMBER_PATTERN.fullmatch(
        original_text
    ):
        return None

    if ROMAN_NUMERAL_ONLY_PATTERN.fullmatch(
        original_text
    ):
        return None

    text = strip_numbering_prefix(
        original_text
    )

    if not text:
        return None

    if is_zone_heading(
        text
    ):
        return 1

    known_heading, _ = (
        match_known_heading(
            original_text
        )
    )

    if known_heading:
        if (
            known_heading.casefold()
            in GLOBAL_SECTION_HEADINGS
        ):
            return 1

        return 2

    if MEASUREMENT_ONLY_PATTERN.fullmatch(
        text
    ):
        return None

    words = text.split()

    # Long lines are normally body paragraphs.
    if len(words) > 12:
        return None

    # A comma is usually a sign of sentence-like body text.
    if "," in text:
        return None

    if text.endswith(
        (
            ".",
            ";",
        )
    ):
        return None

    if SENTENCE_VERB_PATTERN.search(
        text
    ):
        return None

    first_letter = next(
        (
            character
            for character in text
            if character.isalpha()
        ),
        None,
    )

    # Reject lowercase sentence fragments such as:
    # "complies with the following bulk standards:"
    if (
        first_letter is not None
        and first_letter.islower()
    ):
        return None

    if re.match(
        r"^(ARTICLE|CHAPTER|PART)\s+",
        text,
        re.IGNORECASE,
    ):
        return 1

    if re.match(
        r"^(SECTION|§)\s*",
        text,
        re.IGNORECASE,
    ):
        return 2

    if any(
        pattern.search(text)
        for pattern in HEADING_PATTERNS
    ):
        return 2

    font_size = float(
        item.get(
            "font_size",
            0,
        )
    )

    is_bold = bool(
        item.get(
            "is_bold"
        )
    )

    uppercase_ratio = (
        _uppercase_ratio(
            text
        )
    )

    # Unknown headings are accepted only when they are:
    # - short
    # - mostly uppercase
    # - bold or clearly larger than body text
    if (
        len(words) <= 8
        and uppercase_ratio >= 0.80
        and (
            is_bold
            or font_size
            >= body_font_size + 1.5
        )
    ):
        return 1

    return None


# ---------------------------------------------------------------------
# Chunk splitting
# ---------------------------------------------------------------------

def _split_with_overlap(
    items: list[dict[str, Any]],
    max_chars: int,
    overlap_chars: int,
) -> list[list[dict[str, Any]]]:
    """
    Split one semantic section into smaller groups.

    Overlap is applied only inside the same section. Because
    the section is flushed whenever a new heading begins,
    text from two different sections cannot be overlapped.
    """
    if max_chars <= 0:
        raise ValueError(
            "max_chars must be greater than zero."
        )

    if overlap_chars < 0:
        raise ValueError(
            "overlap_chars cannot be negative."
        )

    groups: list[
        list[dict[str, Any]]
    ] = []

    start = 0

    while start < len(items):
        end = start
        current_length = 0

        while end < len(items):
            item_length = (
                len(
                    str(
                        items[end].get(
                            "text",
                            "",
                        )
                    )
                )
                + 1
            )

            if (
                end > start
                and current_length
                + item_length
                > max_chars
            ):
                break

            current_length += (
                item_length
            )

            end += 1

        group = items[start:end]

        if group:
            groups.append(
                group
            )

        if end >= len(items):
            break

        next_start = end
        overlap_length = 0

        while next_start > start:
            previous_length = (
                len(
                    str(
                        items[
                            next_start - 1
                        ].get(
                            "text",
                            "",
                        )
                    )
                )
                + 1
            )

            if (
                overlap_length
                + previous_length
                > overlap_chars
            ):
                break

            next_start -= 1

            overlap_length += (
                previous_length
            )

        if next_start <= start:
            next_start = end

        start = next_start

    return groups


# ---------------------------------------------------------------------
# Main document chunking function
# ---------------------------------------------------------------------

def chunk_extracted_document(
    extracted_path: str | Path,
    output_path: str | Path | None = None,
    max_chars: int = 4200,
    overlap_chars: int = 400,
) -> list[dict[str, Any]]:
    """
    Convert extracted PDF JSON into section-aware JSONL chunks.

    Every chunk preserves:

    - document identity
    - section title
    - section path
    - zone scope
    - page range
    - effective date
    - official source metadata
    - PDF hash
    - table rows when present
    """
    resolved_extracted_path = _resolve_project_path(
        extracted_path
    )

    if not resolved_extracted_path.exists():
        raise SectionChunkingError(
            "Extracted document does not exist: "
            f"{resolved_extracted_path}"
        )

    # ---------------------------------------------------------
    # Load extracted PDF JSON
    # ---------------------------------------------------------
    try:
        with resolved_extracted_path.open(
            "r",
            encoding="utf-8",
        ) as file:
            document = json.load(file)

    except json.JSONDecodeError as exc:
        raise SectionChunkingError(
            "Extracted document contains invalid JSON: "
            f"{resolved_extracted_path}"
        ) from exc

    if not isinstance(document, dict):
        raise SectionChunkingError(
            "Extracted document must contain a JSON object."
        )

    document_id = document.get(
        "document_id"
    )

    if not document_id:
        raise SectionChunkingError(
            "Extracted document is missing document_id."
        )

    pages = document.get(
        "pages",
        [],
    )

    if (
        not isinstance(pages, list)
        or not pages
    ):
        raise SectionChunkingError(
            f"Extracted document "
            f"'{document_id}' contains no pages."
        )

    # ---------------------------------------------------------
    # Analyze document-wide formatting
    # ---------------------------------------------------------
    body_font_size = _body_font_size(
        pages
    )

    running_headers_and_footers = (
        detect_running_headers_and_footers(
            pages
        )
    )

    chunks: list[dict[str, Any]] = []

    section_stack: list[str] = []

    section_items: list[
        dict[str, Any]
    ] = []

    current_zone_scope: str | None = None

    chunk_number = 1

    # ---------------------------------------------------------
    # Save the current section as one or more chunks
    # ---------------------------------------------------------
    def flush_section() -> None:
        """
        Save accumulated section items as one or more chunks.
        """
        nonlocal chunk_number
        nonlocal section_items

        if not section_items:
            return

        groups = _split_with_overlap(
            section_items,
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        )

        for group in groups:
            text_parts = [
                str(
                    item.get(
                        "text",
                        "",
                    )
                ).strip()
                for item in group
                if str(
                    item.get(
                        "text",
                        "",
                    )
                ).strip()
            ]

            text = "\n".join(
                text_parts
            ).strip()

            if not text:
                continue

            page_numbers: list[int] = []

            for item in group:
                page_value = item.get(
                    "page"
                )

                if page_value is None:
                    continue

                try:
                    page_numbers.append(
                        int(page_value)
                    )
                except (
                    TypeError,
                    ValueError,
                ):
                    continue

            if not page_numbers:
                continue

            section_name = (
                section_stack[-1]
                if section_stack
                else "Unclassified"
            )
            section_identity = " | ".join([
                current_zone_scope or "global",
                *section_stack,
            ]).casefold()
            section_id = (
                f"{document_id}:section:"
                f"{hashlib.sha256(section_identity.encode('utf-8')).hexdigest()[:16]}"
            )

            tables = [
                item.get(
                    "rows",
                    [],
                )
                for item in group
                if (
                    item.get("kind")
                    == "table"
                    and item.get("rows")
                )
            ]

            content_kinds = sorted(
                {
                    str(
                        item.get(
                            "kind",
                            "unknown",
                        )
                    )
                    for item in group
                }
            )

            chunk = {
                "chunk_id": (
                    f"{document_id}:"
                    f"{chunk_number:04d}"
                ),
                "document_id": document_id,
                "document": document.get(
                    "document_title"
                ),
                "document_type": document.get(
                    "document_type"
                ),
                "section": section_name,
                "section_id": section_id,
                "section_path": list(
                    section_stack
                ),
                "zone_scope": (
                    current_zone_scope
                ),
                "zone_scope_key": (
                    normalize_zone_scope(
                        current_zone_scope
                    )
                ),
                "page": min(
                    page_numbers
                ),
                "page_start": min(
                    page_numbers
                ),
                "page_end": max(
                    page_numbers
                ),
                "effective_date": (
                    document.get(
                        "effective_date"
                    )
                ),
                "source": document.get(
                    "source_type",
                    "official",
                ),
                "source_page_url": (
                    document.get(
                        "source_page_url"
                    )
                ),
                "download_url": (
                    document.get(
                        "download_url"
                    )
                ),
                "pdf_sha256": (
                    document.get(
                        "pdf_sha256"
                    )
                ),
                "content_kinds": (
                    content_kinds
                ),
                "tables": tables,
                "text": text,
            }

            chunks.append(
                chunk
            )

            chunk_number += 1

        section_items = []

    # ---------------------------------------------------------
    # Process every extracted page and item
    # ---------------------------------------------------------
    for page in pages:
        if not isinstance(page, dict):
            continue

        try:
            page_number = int(
                page.get(
                    "page",
                    0,
                )
            )
        except (
            TypeError,
            ValueError,
        ):
            continue

        if page_number <= 0:
            continue

        page_items = page.get(
            "items",
            [],
        )

        if not isinstance(
            page_items,
            list,
        ):
            continue

        for raw_item in page_items:
            if not isinstance(
                raw_item,
                dict,
            ):
                continue

            item = dict(
                raw_item
            )

            item["page"] = (
                page_number
            )

            original_text = str(
                item.get(
                    "text",
                    "",
                )
            ).strip()

            if not original_text:
                continue

            # -------------------------------------------------
            # Remove recurring page headers and footers.
            #
            # Examples:
            # JACKSON HILL
            # REDEVELOPMENT PLAN
            # recurring page labels
            # -------------------------------------------------
            normalized_item_text = (
                normalize_repeated_line(
                    original_text
                )
            )

            if (
                normalized_item_text
                in running_headers_and_footers
            ):
                continue

            # -------------------------------------------------
            # Detect known zoning section headings.
            #
            # Also supports headings and body text on the same
            # extracted line:
            #
            # C) Affordable Housing Requirements:
            # Developers shall...
            # -------------------------------------------------
            (
                known_heading,
                inline_body,
            ) = match_known_heading(
                original_text
            )

            if known_heading:
                flush_section()

                heading_key = (
                    known_heading.casefold()
                )

                if (
                    heading_key
                    in GLOBAL_SECTION_HEADINGS
                ):
                    # Global sections are not restricted to
                    # the previously active zone.
                    current_zone_scope = None

                    section_stack = [
                        known_heading
                    ]

                else:
                    section_stack = (
                        [
                            current_zone_scope
                        ]
                        if current_zone_scope
                        else []
                    ) + [
                        known_heading
                    ]

                # Preserve正文 when the heading and body were
                # extracted on the same line.
                if inline_body:
                    body_item = dict(
                        item
                    )

                    body_item["text"] = (
                        inline_body
                    )

                    section_items.append(
                        body_item
                    )

                continue

            # -------------------------------------------------
            # Detect strict general headings such as:
            #
            # ZONE 1 - NEIGHBORHOOD MIXED USE
            # ARTICLE IV
            # DESIGN STANDARDS
            # -------------------------------------------------
            heading_level = (
                detect_heading_level(
                    item,
                    body_font_size,
                )
            )

            if heading_level is not None:
                flush_section()

                heading_text = (
                    strip_numbering_prefix(
                        original_text
                    )
                )

                if not heading_text:
                    continue

                if is_zone_heading(
                    heading_text
                ):
                    current_zone_scope = (
                        clean_zone_heading(
                            heading_text
                        )
                    )

                    section_stack = [
                        current_zone_scope
                    ]

                elif heading_level == 1:
                    # A new general top-level heading ends
                    # the previously active zone scope.
                    current_zone_scope = None

                    section_stack = [
                        heading_text
                    ]

                else:
                    section_stack = (
                        [
                            current_zone_scope
                        ]
                        if current_zone_scope
                        else []
                    ) + [
                        heading_text
                    ]

                continue

            # -------------------------------------------------
            # Ordinary body text and table content
            # -------------------------------------------------
            section_items.append(
                item
            )

    # Save the final section after all pages are processed.
    flush_section()

    # ---------------------------------------------------------
    # Resolve output JSONL path
    # ---------------------------------------------------------
    if output_path is None:
        resolved_output_path = (
            CHUNKS_DIR
            / f"{document_id}.jsonl"
        )
    else:
        resolved_output_path = (
            _resolve_project_path(
                output_path
            )
        )

    resolved_output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # ---------------------------------------------------------
    # Write one JSON object per line
    # ---------------------------------------------------------
    with resolved_output_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        for chunk in chunks:
            file.write(
                json.dumps(
                    chunk,
                    ensure_ascii=False,
                )
                + "\n"
            )

    return chunks
