from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.llm.phase6_artifact_adapter import (
    Phase6ArtifactAdapterError,
    build_evidence_package_from_phase6_payloads,
    load_evidence_package_from_phase6_files,
)
from src.schemas.structured_zoning_answer import (
    ZoningTopic,
)


ADDRESS = "127-129 Warner Ave, Jersey City, NJ"

CHUNK = {
    "chunk_id": "jackson_hill_rdp_chunk_001",
    "document_id": "jackson_hill_rdp",
    "section_title": "Zone 1 - Neighborhood Mixed Use",
    "page_number": 20,
    "text": (
        "The property is located in Zone 1 - "
        "Neighborhood Mixed Use."
    ),
}


def make_bundle() -> dict:
    return {
        "documents": [
            {
                "document_id": "jackson_hill_rdp",
                "document_title": (
                    "Jackson Hill Redevelopment Plan"
                ),
            }
        ],
        "questions": [
            {
                "topic": "zonescope",
                "retrieved_chunks": [CHUNK],
            },
            {
                "topic": "building_coverage",
                "retrieved_chunks": [],
            },
        ],
    }


def test_builds_package_from_nested_phase6_payloads() -> None:
    package = build_evidence_package_from_phase6_payloads(
        prompt_text="Use only the supplied zoning evidence.",
        evidence_bundle_payload=make_bundle(),
        normalized_result_payload={
            "property": {
                "normalized_address": ADDRESS,
            }
        },
    )

    assert package.address == ADDRESS

    assert package.requested_topics == [
        ZoningTopic.ZONE_SCOPE,
        ZoningTopic.BUILDING_COVERAGE,
    ]

    assert len(package.chunks) == 1

    chunk = package.chunks[0]

    assert chunk.chunk_id == (
        "jackson_hill_rdp_chunk_001"
    )

    assert chunk.document_title == (
        "Jackson Hill Redevelopment Plan"
    )


def test_explicit_address_and_topics_override_discovery() -> None:
    package = build_evidence_package_from_phase6_payloads(
        prompt_text="Use only the supplied zoning evidence.",
        evidence_bundle_payload=make_bundle(),
        normalized_result_payload={
            "normalized_address": "Wrong Address",
        },
        address=ADDRESS,
        topics=[
            "zonescope",
            "permitted_uses",
        ],
    )

    assert package.address == ADDRESS

    assert package.requested_topics == [
        ZoningTopic.ZONE_SCOPE,
        ZoningTopic.PERMITTED_USES,
    ]


def test_duplicate_identical_chunks_are_deduplicated() -> None:
    bundle = make_bundle()

    bundle["questions"][1]["retrieved_chunks"] = [
        dict(CHUNK)
    ]

    package = build_evidence_package_from_phase6_payloads(
        prompt_text="Use only the supplied zoning evidence.",
        evidence_bundle_payload=bundle,
        normalized_result_payload={
            "normalized_address": ADDRESS,
        },
    )

    assert len(package.chunks) == 1


def test_conflicting_duplicate_chunks_are_rejected() -> None:
    bundle = make_bundle()

    conflicting_chunk = dict(CHUNK)
    conflicting_chunk["text"] = "Different evidence text."

    bundle["questions"][1]["retrieved_chunks"] = [
        conflicting_chunk
    ]

    with pytest.raises(
        Phase6ArtifactAdapterError,
        match="Conflicting evidence records",
    ):
        build_evidence_package_from_phase6_payloads(
            prompt_text="Use only the supplied zoning evidence.",
            evidence_bundle_payload=bundle,
            normalized_result_payload={
                "normalized_address": ADDRESS,
            },
        )


def test_missing_evidence_chunks_are_rejected() -> None:
    bundle = {
        "questions": [
            {
                "topic": "zonescope",
                "retrieved_chunks": [],
            }
        ]
    }

    with pytest.raises(
        Phase6ArtifactAdapterError,
        match="No complete evidence chunks",
    ):
        build_evidence_package_from_phase6_payloads(
            prompt_text="Use only the supplied zoning evidence.",
            evidence_bundle_payload=bundle,
            normalized_result_payload={
                "normalized_address": ADDRESS,
            },
        )


def test_missing_topics_are_rejected() -> None:
    bundle = {
        "documents": [
            {
                "document_id": "jackson_hill_rdp",
                "document_title": (
                    "Jackson Hill Redevelopment Plan"
                ),
            }
        ],
        "retrieved_chunks": [CHUNK],
    }

    with pytest.raises(
        Phase6ArtifactAdapterError,
        match="No supported zoning topics",
    ):
        build_evidence_package_from_phase6_payloads(
            prompt_text="Use only the supplied zoning evidence.",
            evidence_bundle_payload=bundle,
            normalized_result_payload={
                "normalized_address": ADDRESS,
            },
        )


def test_missing_address_is_rejected() -> None:
    with pytest.raises(
        Phase6ArtifactAdapterError,
        match="property address could not be found",
    ):
        build_evidence_package_from_phase6_payloads(
            prompt_text="Use only the supplied zoning evidence.",
            evidence_bundle_payload=make_bundle(),
            normalized_result_payload={},
        )


def test_loads_package_from_phase6_files(
    tmp_path: Path,
) -> None:
    prompt_path = tmp_path / "zoning_answer_prompt.txt"
    bundle_path = tmp_path / "evidence_bundle.json"
    result_path = tmp_path / "normalized_zoning_result.json"

    prompt_path.write_text(
        "Use only the supplied zoning evidence.",
        encoding="utf-8",
    )

    bundle_path.write_text(
        json.dumps(make_bundle()),
        encoding="utf-8",
    )

    result_path.write_text(
        json.dumps(
            {
                "property": {
                    "normalized_address": ADDRESS,
                }
            }
        ),
        encoding="utf-8",
    )

    package = load_evidence_package_from_phase6_files(
        prompt_path=prompt_path,
        evidence_bundle_path=bundle_path,
        normalized_result_path=result_path,
    )

    assert package.address == ADDRESS
    assert len(package.chunks) == 1

def test_discovers_raw_address_from_property_record() -> None:
    package = build_evidence_package_from_phase6_payloads(
        prompt_text="Use only the supplied zoning evidence.",
        evidence_bundle_payload=make_bundle(),
        normalized_result_payload={
            "property_record": {
                "raw_address": ADDRESS,
            }
        },
    )

    assert package.address == ADDRESS

def test_discovers_formatted_address_from_nested_property() -> None:
    package = build_evidence_package_from_phase6_payloads(
        prompt_text="Use only the supplied zoning evidence.",
        evidence_bundle_payload=make_bundle(),
        normalized_result_payload={
            "result": {
                "property": {
                    "formatted_address": ADDRESS,
                }
            }
        },
    )

    assert package.address == ADDRESS

def test_document_title_override_is_used() -> None:
    bundle = {
        "questions": [
            {
                "topic": "zonescope",
                "retrieved_chunks": [CHUNK],
            }
        ]
    }

    package = build_evidence_package_from_phase6_payloads(
        prompt_text="Use only the supplied zoning evidence.",
        evidence_bundle_payload=bundle,
        normalized_result_payload={
            "normalized_address": ADDRESS,
        },
        document_title_overrides={
            "jackson_hill_rdp": (
                "Jackson Hill Redevelopment Plan"
            ),
        },
    )

    assert package.chunks[0].document_id == (
        "jackson_hill_rdp"
    )

    assert package.chunks[0].document_title == (
        "Jackson Hill Redevelopment Plan"
    )

def test_address_can_be_extracted_from_prompt() -> None:
    package = build_evidence_package_from_phase6_payloads(
        prompt_text=(
            "PROPERTY CONTEXT\n"
            "Address: 127-129 Warner Ave, Jersey City, NJ\n"
            "Use only the supplied zoning evidence."
        ),
        evidence_bundle_payload=make_bundle(),
        normalized_result_payload={},
    )

    assert package.address == ADDRESS

def test_known_document_title_fallback_is_used() -> None:
    bundle = {
        "questions": [
            {
                "topic": "zonescope",
                "retrieved_chunks": [
                    {
                        "chunk_id": "jackson_hill_rdp:0011",
                        "document_id": "jackson_hill_rdp",
                        "section_title": (
                            "Zone 1 - Neighborhood Mixed Use"
                        ),
                        "page_number": 20,
                        "text": (
                            "The property is located in Zone 1."
                        ),
                    }
                ],
            }
        ]
    }

    package = build_evidence_package_from_phase6_payloads(
        prompt_text="Use only the supplied evidence.",
        evidence_bundle_payload=bundle,
        normalized_result_payload={
            "normalized_address": ADDRESS,
        },
    )

    assert len(package.chunks) == 1

    assert package.chunks[0].document_title == (
        "Jackson Hill Redevelopment Plan"
    )

def test_prompt_requested_topics_are_merged() -> None:
    prompt = """
You are answering zoning questions.

Requested Topics:
- zonescope
- permitted_uses
- building_coverage

Evidence:
Use only the chunks below.
""".strip()

    bundle = {
        "documents": [
            {
                "document_id": "jackson_hill_rdp",
                "document_title": (
                    "Jackson Hill Redevelopment Plan"
                ),
            }
        ],
        "questions": [
            {
                "topic": "zonescope",
                "retrieved_chunks": [CHUNK],
            }
        ],
    }

    package = build_evidence_package_from_phase6_payloads(
        prompt_text=prompt,
        evidence_bundle_payload=bundle,
        normalized_result_payload={
            "normalized_address": ADDRESS,
        },
    )

    assert package.requested_topics == [
        ZoningTopic.ZONE_SCOPE,
        ZoningTopic.PERMITTED_USES,
        ZoningTopic.BUILDING_COVERAGE,
    ]


def test_normalized_result_topics_are_merged() -> None:
    bundle = {
        "documents": [
            {
                "document_id": "jackson_hill_rdp",
                "document_title": (
                    "Jackson Hill Redevelopment Plan"
                ),
            }
        ],
        "questions": [
            {
                "topic": "zonescope",
                "retrieved_chunks": [CHUNK],
            }
        ],
    }

    normalized_result = {
        "normalized_address": ADDRESS,
        "question_decomposition": [
            {
                "topic": "zonescope",
            },
            {
                "topic": "permitted_uses",
            },
            {
                "topic": "building_coverage",
            },
        ],
    }

    package = build_evidence_package_from_phase6_payloads(
        prompt_text="Use only supplied evidence.",
        evidence_bundle_payload=bundle,
        normalized_result_payload=normalized_result,
    )

    assert package.requested_topics == [
        ZoningTopic.ZONE_SCOPE,
        ZoningTopic.PERMITTED_USES,
        ZoningTopic.BUILDING_COVERAGE,
    ]


def test_evidence_heading_is_not_treated_as_requested_topic() -> None:
    prompt = """
Requested Topics:
- zonescope

## Evidence

### Prohibited Uses

The following uses are prohibited.
""".strip()

    package = build_evidence_package_from_phase6_payloads(
        prompt_text=prompt,
        evidence_bundle_payload=make_bundle(),
        normalized_result_payload={
            "normalized_address": ADDRESS,
        },
    )

    assert package.requested_topics == [
        ZoningTopic.ZONE_SCOPE,
        ZoningTopic.BUILDING_COVERAGE,
    ]

    assert ZoningTopic.PROHIBITED_USES not in (
        package.requested_topics
    )