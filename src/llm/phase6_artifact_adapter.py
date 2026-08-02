from __future__ import annotations

import json
import re
from collections.abc import Collection, Iterator, Mapping
from pathlib import Path
from typing import Any

from src.schemas.evidence_package import (
    EvidenceChunk,
    EvidencePackage,
)
from src.schemas.structured_zoning_answer import (
    ZoningTopic,
)


class Phase6ArtifactAdapterError(ValueError):
    """
    Raised when Phase 6 artifacts cannot be converted into an
    authoritative EvidencePackage.
    """


_TOPIC_ALIASES: dict[str, ZoningTopic] = {
    "zonescope": ZoningTopic.ZONE_SCOPE,
    "zone_scope": ZoningTopic.ZONE_SCOPE,
    "zoning_scope": ZoningTopic.ZONE_SCOPE,
    "applicable_zone": ZoningTopic.ZONE_SCOPE,
    "applicable_zoning": ZoningTopic.ZONE_SCOPE,

    "permitted_use": ZoningTopic.PERMITTED_USES,
    "permitted_uses": ZoningTopic.PERMITTED_USES,
    "allowed_use": ZoningTopic.PERMITTED_USES,
    "allowed_uses": ZoningTopic.PERMITTED_USES,

    "prohibited_use": ZoningTopic.PROHIBITED_USES,
    "prohibited_uses": ZoningTopic.PROHIBITED_USES,

    "conditional_use": ZoningTopic.CONDITIONAL_USES,
    "conditional_uses": ZoningTopic.CONDITIONAL_USES,

    "setback": ZoningTopic.SETBACKS,
    "setbacks": ZoningTopic.SETBACKS,
    "yard_requirement": ZoningTopic.SETBACKS,
    "yard_requirements": ZoningTopic.SETBACKS,

    "building_coverage": ZoningTopic.BUILDING_COVERAGE,
    "maximum_building_coverage": ZoningTopic.BUILDING_COVERAGE,

    "lot_coverage": ZoningTopic.LOT_COVERAGE,
    "maximum_lot_coverage": ZoningTopic.LOT_COVERAGE,

    "height": ZoningTopic.BUILDING_HEIGHT,
    "building_height": ZoningTopic.BUILDING_HEIGHT,
    "maximum_building_height": ZoningTopic.BUILDING_HEIGHT,

    "density": ZoningTopic.DENSITY,
    "residential_density": ZoningTopic.DENSITY,

    "parking": ZoningTopic.PARKING,
    "parking_requirements": ZoningTopic.PARKING,

    "affordable_housing": ZoningTopic.AFFORDABLE_HOUSING,
    "affordable_housing_requirements": (
        ZoningTopic.AFFORDABLE_HOUSING
    ),

    "other": ZoningTopic.OTHER,
}


_TOPIC_FIELD_NAMES = (
    "requested_topics",
    "topics",
    "topic",
    "zoning_topic",
    "question_topic",
    "question_type",
    "check_type",
    "check_name",
    "category",
)

_REQUESTED_TOPICS_HEADER_PATTERN = re.compile(
    r"""
    ^\s*
    (?:\#{1,6}\s*)?
    (?:
        requested[\s_-]+topics
        |
        zoning[\s_-]+topics
        |
        question[\s_-]+topics
        |
        requested[\s_-]+zoning[\s_-]+topics
    )
    \s*:?
    \s*(?P<tail>.*)
    $
    """,
    re.IGNORECASE | re.VERBOSE,
)


_EXPLICIT_TOPIC_LINE_PATTERN = re.compile(
    r"""
    ^\s*
    (?:[-*+]\s*)?
    (?:
        topic
        |
        zoning[\s_-]+topic
        |
        question[\s_-]+topic
        |
        question[\s_-]+type
        |
        category
    )
    \s*[:=]\s*
    (?P<topic>.+?)
    \s*$
    """,
    re.IGNORECASE | re.VERBOSE,
)


_MARKDOWN_HEADING_PATTERN = re.compile(
    r"^\s*\#{1,6}\s+"
)


_BULLET_PREFIX_PATTERN = re.compile(
    r"""
    ^\s*
    (?:
        [-*+]
        |
        \d+[.)]
    )
    \s+
    """,
    re.VERBOSE,
)

_ADDRESS_FIELD_NAMES = (
    "normalized_address",
    "property_address",
    "input_address",
    "raw_address",
    "resolved_address",
    "formatted_address",
    "display_address",
    "full_address",
    "address",
)


_CHUNK_ID_FIELD_NAMES = (
    "chunk_id",
    "evidence_chunk_id",
    "source_chunk_id",
)


_CHUNK_TEXT_FIELD_NAMES = (
    "text",
    "chunk_text",
    "evidence_text",
    "content",
    "excerpt",
)


_DOCUMENT_ID_FIELD_NAMES = (
    "document_id",
    "source_document_id",
    "source_id",
)


_DOCUMENT_TITLE_FIELD_NAMES = (
    "document_title",
    "source_document_title",
    "document_name",
    "source_title",
    "source_name",
    "plan_title",
    "plan_name",
)


# Deterministic fallback for documents already known to the application.
# This is used only when the Phase 6 artifact and caller-provided overrides
# do not contain a document title.
_KNOWN_DOCUMENT_TITLES: dict[str, str] = {
    "jackson_hill_rdp": "Jackson Hill Redevelopment Plan",
}


_SECTION_TITLE_FIELD_NAMES = (
    "section_title",
    "section_heading",
    "heading",
    "heading_path",
    "section",
)


_PAGE_NUMBER_FIELD_NAMES = (
    "page_number",
    "page",
    "page_start",
    "start_page",
)


_METADATA_CONTAINER_NAMES = (
    "metadata",
    "source",
    "document",
)


_ADDRESS_PROMPT_PATTERNS = (
    re.compile(
        r"(?im)^\s*(?:property\s+address|normalized\s+address|"
        r"input\s+address|address)\s*:\s*(.+?)\s*$"
    ),
    re.compile(
        r"(?im)^\s*property\s*=\s*(.+?)\s*$"
    ),
)


def _normalize_key(value: str) -> str:
    return re.sub(
        r"[^a-z0-9]+",
        "_",
        value.casefold(),
    ).strip("_")


def _walk_mappings(
    value: Any,
) -> Iterator[Mapping[str, Any]]:
    if isinstance(value, Mapping):
        yield value

        for child in value.values():
            yield from _walk_mappings(child)

    elif isinstance(value, list):
        for child in value:
            yield from _walk_mappings(child)


def _direct_lookup(
    mapping: Mapping[str, Any],
    field_names: Collection[str],
) -> Any:
    normalized_mapping = {
        _normalize_key(str(key)): value
        for key, value in mapping.items()
    }

    for field_name in field_names:
        normalized_name = _normalize_key(field_name)

        if normalized_name in normalized_mapping:
            return normalized_mapping[normalized_name]

    return None


def _lookup(
    mapping: Mapping[str, Any],
    field_names: Collection[str],
) -> Any:
    value = _direct_lookup(
        mapping,
        field_names,
    )

    if value is not None:
        return value

    for container_name in _METADATA_CONTAINER_NAMES:
        container = _direct_lookup(
            mapping,
            [container_name],
        )

        if isinstance(container, Mapping):
            value = _direct_lookup(
                container,
                field_names,
            )

            if value is not None:
                return value

    return None


def _as_text(
    value: Any,
) -> str | None:
    if value is None or isinstance(value, bool):
        return None

    if isinstance(value, (str, int, float)):
        text = str(value).strip()
        return text or None

    if isinstance(value, list):
        parts = [
            text
            for item in value
            if (text := _as_text(item)) is not None
        ]

        if parts:
            return " > ".join(parts)

    return None


def _as_page_number(
    value: Any,
) -> int | None:
    if value is None or isinstance(value, bool):
        return None

    if isinstance(value, int):
        return value if value >= 1 else None

    if isinstance(value, float) and value.is_integer():
        integer_value = int(value)
        return integer_value if integer_value >= 1 else None

    text = _as_text(value)

    if text is None:
        return None

    match = re.search(
        r"\d+",
        text,
    )

    if match is None:
        return None

    page_number = int(match.group())

    return page_number if page_number >= 1 else None


def _topic_from_value(
    value: Any,
) -> ZoningTopic | None:
    text = _as_text(value)

    if text is None:
        return None

    text = text.strip()

    # Remove common Markdown and JSON-style wrappers.
    text = text.strip(
        "`*_[](){}\"'"
    )

    normalized = _normalize_key(text)

    return _TOPIC_ALIASES.get(normalized)


def _append_unique_topic(
    topics: list[ZoningTopic],
    topic: ZoningTopic | None,
) -> None:
    if topic is not None and topic not in topics:
        topics.append(topic)


def _extract_topics(
    payload: Any,
) -> list[ZoningTopic]:
    topics: list[ZoningTopic] = []

    for mapping in _walk_mappings(payload):
        # A topic may be represented as a dictionary key:
        #
        # {
        #     "zonescope": {...},
        #     "building_coverage": {...},
        # }
        for key in mapping:
            _append_unique_topic(
                topics,
                _topic_from_value(key),
            )

        for field_name in _TOPIC_FIELD_NAMES:
            raw_value = _direct_lookup(
                mapping,
                [field_name],
            )

            if isinstance(raw_value, list):
                for item in raw_value:
                    _append_unique_topic(
                        topics,
                        _topic_from_value(item),
                    )
            else:
                _append_unique_topic(
                    topics,
                    _topic_from_value(raw_value),
                )

    return topics


def _extend_unique_topics(
    destination: list[ZoningTopic],
    source: Collection[ZoningTopic],
) -> None:
    for topic in source:
        _append_unique_topic(
            destination,
            topic,
        )


def _split_topic_candidates(
    value: str,
) -> list[str]:
    """
    Split a requested-topic line into likely topic labels.

    Supported examples:

        zonescope, permitted_uses, building_coverage
        zonescope; permitted uses; building coverage
        zonescope and permitted uses
        building_coverage - maximum building coverage
    """

    cleaned = value.strip()

    if not cleaned:
        return []

    cleaned = re.sub(
        r"\s+(?:and|&)\s+",
        ",",
        cleaned,
        flags=re.IGNORECASE,
    )

    parts = re.split(
        r"[,;|]",
        cleaned,
    )

    candidates: list[str] = []

    for part in parts:
        candidate = part.strip()

        if not candidate:
            continue

        candidate = _BULLET_PREFIX_PATTERN.sub(
            "",
            candidate,
        )

        candidate = candidate.strip(
            "`*_[](){}\"'"
        )

        # Permit descriptions after a spaced dash or colon:
        #
        # building_coverage — determine maximum coverage
        # permitted_uses: identify allowed principal uses
        descriptive_split = re.split(
            r"\s+[–—-]\s+|:\s+",
            candidate,
            maxsplit=1,
        )

        if descriptive_split:
            candidate = descriptive_split[0].strip()

        if candidate:
            candidates.append(candidate)

    return candidates


def _extract_topics_from_prompt(
    prompt_text: str,
) -> list[ZoningTopic]:
    """
    Extract explicitly requested topics from the Phase 6 prompt.

    This intentionally does not treat arbitrary evidence headings such as
    'Prohibited Uses' as requested questions. It only reads:

        - requested-topics blocks
        - explicit Topic: ... lines
        - Question Topic: ... lines
    """

    topics: list[ZoningTopic] = []
    inside_requested_topics_block = False

    for raw_line in prompt_text.splitlines():
        line = raw_line.strip()

        if not line:
            continue

        header_match = _REQUESTED_TOPICS_HEADER_PATTERN.match(
            line
        )

        if header_match is not None:
            inside_requested_topics_block = True

            tail = header_match.group("tail").strip()

            for candidate in _split_topic_candidates(
                tail
            ):
                _append_unique_topic(
                    topics,
                    _topic_from_value(candidate),
                )

            continue

        explicit_match = _EXPLICIT_TOPIC_LINE_PATTERN.match(
            line
        )

        if explicit_match is not None:
            for candidate in _split_topic_candidates(
                explicit_match.group("topic")
            ):
                _append_unique_topic(
                    topics,
                    _topic_from_value(candidate),
                )

            continue

        if not inside_requested_topics_block:
            continue

        # A new Markdown section ends the requested-topics block.
        if _MARKDOWN_HEADING_PATTERN.match(line):
            inside_requested_topics_block = False
            continue

        bullet_match = _BULLET_PREFIX_PATTERN.match(
            line
        )

        if bullet_match is not None:
            topic_text = _BULLET_PREFIX_PATTERN.sub(
                "",
                line,
            )

            matched_topic = False

            for candidate in _split_topic_candidates(
                topic_text
            ):
                topic = _topic_from_value(candidate)

                if topic is not None:
                    matched_topic = True

                _append_unique_topic(
                    topics,
                    topic,
                )

            if matched_topic:
                continue

        # Also support a plain canonical topic on its own line.
        plain_topic = _topic_from_value(line)

        if plain_topic is not None:
            _append_unique_topic(
                topics,
                plain_topic,
            )
            continue

        # An unrelated line means the requested-topic list has ended.
        inside_requested_topics_block = False

    return topics


def _coerce_explicit_topics(
    topics: Collection[ZoningTopic | str],
) -> list[ZoningTopic]:
    resolved: list[ZoningTopic] = []

    for value in topics:
        if isinstance(value, ZoningTopic):
            topic = value
        else:
            topic = _topic_from_value(value)

            if topic is None:
                supported_values = sorted(
                    topic_value.value
                    for topic_value in ZoningTopic
                )

                raise Phase6ArtifactAdapterError(
                    f"Unsupported zoning topic {value!r}. "
                    f"Supported topics: {supported_values}"
                )

        _append_unique_topic(
            resolved,
            topic,
        )

    return resolved


def _find_first_text(
    payload: Any,
    field_names: Collection[str],
) -> str | None:
    for mapping in _walk_mappings(payload):
        value = _lookup(
            mapping,
            field_names,
        )

        text = _as_text(value)

        if text:
            return text

    return None


def _extract_address_from_prompt(
    prompt_text: str,
) -> str | None:
    """
    Extract a property address from common Phase 6 prompt labels.

    Examples supported:

        Address: 127-129 Warner Ave, Jersey City, NJ
        Property Address: 127-129 Warner Ave, Jersey City, NJ
        Normalized Address: 127-129 Warner Ave, Jersey City, NJ
    """

    for pattern in _ADDRESS_PROMPT_PATTERNS:
        match = pattern.search(prompt_text)

        if match is None:
            continue

        address = match.group(1).strip()

        if address:
            return address

    return None


def _extract_document_catalog(
    payload: Any,
) -> dict[str, str]:
    catalog: dict[str, str] = {}

    for mapping in _walk_mappings(payload):
        document_id = _as_text(
            _lookup(
                mapping,
                _DOCUMENT_ID_FIELD_NAMES,
            )
        )

        document_title = _as_text(
            _lookup(
                mapping,
                _DOCUMENT_TITLE_FIELD_NAMES,
            )
        )

        if document_id is None or document_title is None:
            continue

        existing_title = catalog.get(document_id)

        if (
            existing_title is not None
            and existing_title.casefold()
            != document_title.casefold()
        ):
            raise Phase6ArtifactAdapterError(
                "Conflicting document titles were found for "
                f"document_id={document_id!r}: "
                f"{existing_title!r} and {document_title!r}."
            )

        catalog[document_id] = document_title

    return catalog


def _normalize_document_title_overrides(
    document_title_overrides: Mapping[str, str] | None,
) -> dict[str, str]:
    """
    Normalize caller-provided document-title overrides.

    Empty IDs and empty titles are ignored. This keeps the public adapter
    permissive while ensuring that only usable mappings reach chunk parsing.
    """

    return {
        str(document_id).strip(): str(document_title).strip()
        for document_id, document_title in (
            document_title_overrides or {}
        ).items()
        if str(document_id).strip()
        and str(document_title).strip()
    }


def _build_chunk_candidate(
    mapping: Mapping[str, Any],
    *,
    document_catalog: Mapping[str, str],
    document_title_overrides: Mapping[str, str],
) -> EvidenceChunk | None:
    chunk_id = _as_text(
        _lookup(
            mapping,
            _CHUNK_ID_FIELD_NAMES,
        )
    )

    text = _as_text(
        _lookup(
            mapping,
            _CHUNK_TEXT_FIELD_NAMES,
        )
    )

    # Ignore dictionaries that merely mention a chunk ID or contain
    # ordinary content. A real evidence chunk must contain both.
    if chunk_id is None or text is None:
        return None

    document_id = _as_text(
        _lookup(
            mapping,
            _DOCUMENT_ID_FIELD_NAMES,
        )
    )

    if document_id is None:
        raise Phase6ArtifactAdapterError(
            f"Evidence chunk {chunk_id!r} has no document_id."
        )

    document_title = _as_text(
        _lookup(
            mapping,
            _DOCUMENT_TITLE_FIELD_NAMES,
        )
    )

    # Title resolution order:
    #
    # 1. Metadata attached directly to the chunk.
    # 2. Explicit caller-provided override.
    # 3. Document catalog extracted from the Phase 6 artifact.
    # 4. Deterministic application fallback for known documents.
    # 5. Generic title fields used by older artifact formats.
    if document_title is None:
        document_title = document_title_overrides.get(
            document_id
        )

    if document_title is None:
        document_title = document_catalog.get(
            document_id
        )

    if document_title is None:
        document_title = _KNOWN_DOCUMENT_TITLES.get(
            document_id
        )

    if document_title is None:
        document_title = _as_text(
            _lookup(
                mapping,
                (
                    "title",
                    "plan_title",
                    "plan_name",
                    "source_title",
                    "document_name",
                ),
            )
        )

    if document_title is None:
        raise Phase6ArtifactAdapterError(
            f"Evidence chunk {chunk_id!r} has no document_title, "
            f"and document {document_id!r} was not found in the "
            "Phase 6 metadata, explicit overrides, known-document "
            "title mappings, or legacy title fields."
        )

    section_title = _as_text(
        _lookup(
            mapping,
            _SECTION_TITLE_FIELD_NAMES,
        )
    )

    page_number = _as_page_number(
        _lookup(
            mapping,
            _PAGE_NUMBER_FIELD_NAMES,
        )
    )

    return EvidenceChunk(
        chunk_id=chunk_id,
        document_id=document_id,
        document_title=document_title,
        section_title=section_title,
        page_number=page_number,
        text=text,
    )


def _extract_chunks(
    payload: Any,
    *,
    document_title_overrides: Mapping[str, str] | None = None,
) -> list[EvidenceChunk]:
    document_catalog = _extract_document_catalog(
        payload
    )

    resolved_title_overrides = (
        _normalize_document_title_overrides(
            document_title_overrides
        )
    )

    chunks_by_id: dict[str, EvidenceChunk] = {}

    for mapping in _walk_mappings(payload):
        chunk = _build_chunk_candidate(
            mapping,
            document_catalog=document_catalog,
            document_title_overrides=resolved_title_overrides,
        )

        if chunk is None:
            continue

        existing_chunk = chunks_by_id.get(
            chunk.chunk_id
        )

        if existing_chunk is None:
            chunks_by_id[chunk.chunk_id] = chunk
            continue

        if existing_chunk != chunk:
            raise Phase6ArtifactAdapterError(
                "Conflicting evidence records were found for "
                f"chunk_id={chunk.chunk_id!r}."
            )

    return list(chunks_by_id.values())


def build_evidence_package_from_phase6_payloads(
    *,
    prompt_text: str,
    evidence_bundle_payload: Any,
    normalized_result_payload: Any | None = None,
    address: str | None = None,
    topics: Collection[ZoningTopic | str] | None = None,
    document_title_overrides: Mapping[str, str] | None = None,
) -> EvidencePackage:
    """
    Convert already-loaded Phase 6 artifacts into an EvidencePackage.
    """

    normalized_prompt = prompt_text.strip()

    if not normalized_prompt:
        raise Phase6ArtifactAdapterError(
            "The Phase 6 zoning answer prompt is empty."
        )

    resolved_address = (
        address.strip()
        if address is not None and address.strip()
        else None
    )

    if (
        resolved_address is None
        and normalized_result_payload is not None
    ):
        resolved_address = _find_first_text(
            normalized_result_payload,
            _ADDRESS_FIELD_NAMES,
        )

    if resolved_address is None:
        resolved_address = _find_first_text(
            evidence_bundle_payload,
            _ADDRESS_FIELD_NAMES,
        )

    if resolved_address is None:
        resolved_address = _extract_address_from_prompt(
            normalized_prompt
        )

    if resolved_address is None:
        raise Phase6ArtifactAdapterError(
            "The property address could not be found in the Phase 6 "
            "JSON artifacts or zoning answer prompt. Pass an explicit "
            "address with --address."
        )

    if topics is not None:
        resolved_topics = _coerce_explicit_topics(
            topics
        )
    else:
        resolved_topics: list[ZoningTopic] = []

        # The prompt is the closest representation of what was actually
        # requested from the LLM, so preserve its topic ordering first.
        prompt_topics = _extract_topics_from_prompt(
            normalized_prompt
        )

        _extend_unique_topics(
            resolved_topics,
            prompt_topics,
        )

        # The normalized Phase 6 result may contain decomposed questions,
        # including topics that produced zero retrieved chunks.
        if normalized_result_payload is not None:
            normalized_result_topics = _extract_topics(
                normalized_result_payload
            )

            _extend_unique_topics(
                resolved_topics,
                normalized_result_topics,
            )

        # Finally merge topics represented by actual evidence groups.
        bundle_topics = _extract_topics(
            evidence_bundle_payload
        )

        _extend_unique_topics(
            resolved_topics,
            bundle_topics,
        )

    if not resolved_topics:
        raise Phase6ArtifactAdapterError(
            "No supported zoning topics were found in the "
            "Phase 6 artifacts."
        )

    chunks = _extract_chunks(
        evidence_bundle_payload,
        document_title_overrides=document_title_overrides,
    )

    if not chunks:
        raise Phase6ArtifactAdapterError(
            "No complete evidence chunks were found in "
            "evidence_bundle.json."
        )

    return EvidencePackage(
        address=resolved_address,
        evidence_prompt=normalized_prompt,
        requested_topics=resolved_topics,
        chunks=chunks,
    )


def _read_json_file(
    path: Path,
) -> Any:
    try:
        content = path.read_text(
            encoding="utf-8-sig",
        )
    except FileNotFoundError as exc:
        raise Phase6ArtifactAdapterError(
            f"Phase 6 artifact does not exist: {path}"
        ) from exc

    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        raise Phase6ArtifactAdapterError(
            f"Phase 6 artifact contains invalid JSON: {path}. "
            f"Line {exc.lineno}, column {exc.colno}."
        ) from exc


def load_evidence_package_from_phase6_files(
    *,
    prompt_path: str | Path,
    evidence_bundle_path: str | Path,
    normalized_result_path: str | Path | None = None,
    address: str | None = None,
    topics: Collection[ZoningTopic | str] | None = None,
    document_title_overrides: Mapping[str, str] | None = None,
) -> EvidencePackage:
    """
    Load current Phase 6 output files and convert them to EvidencePackage.
    """

    resolved_prompt_path = Path(prompt_path)
    resolved_bundle_path = Path(evidence_bundle_path)

    try:
        prompt_text = resolved_prompt_path.read_text(
            encoding="utf-8-sig",
        )
    except FileNotFoundError as exc:
        raise Phase6ArtifactAdapterError(
            f"Phase 6 prompt does not exist: "
            f"{resolved_prompt_path}"
        ) from exc

    evidence_bundle_payload = _read_json_file(
        resolved_bundle_path
    )

    normalized_result_payload: Any | None = None

    if normalized_result_path is not None:
        normalized_result_payload = _read_json_file(
            Path(normalized_result_path)
        )

    return build_evidence_package_from_phase6_payloads(
        prompt_text=prompt_text,
        evidence_bundle_payload=evidence_bundle_payload,
        normalized_result_payload=normalized_result_payload,
        address=address,
        topics=topics,
        document_title_overrides=document_title_overrides,
    )