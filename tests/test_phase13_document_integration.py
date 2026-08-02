from __future__ import annotations

import pytest
from dataclasses import replace

from src.agent.feasibility_orchestrator import run_feasibility_analysis
from src.agent.schemas import AgentRunRequest, GetRegulatoryDocumentsToolInput
from src.agent.tools import AgentTools
from src.agent.question_decomposition import retrieve_question_bundle
from src.document_resolver import resolve_applicable_documents
from src.schemas.property import PropertyRecord, ZoningRecord
from src.zoning_retrieval import search_chunks
from tests.test_agent_orchestrator import _dependencies


def _property(address: str) -> PropertyRecord:
    return PropertyRecord(normalized_address=address, source_name="Local audited fixture")


def test_agent_tool_resolves_ldo_for_r1_without_redevelopment_plan() -> None:
    output = AgentTools().get_regulatory_documents(
        GetRegulatoryDocumentsToolInput(
            property_record=_property("285 Liberty Ave, Jersey City, NJ"),
            zoning_context=ZoningRecord(base_zone="R-1"),
        )
    )
    assert output.applicable_document_resolution is not None
    assert output.documents[0].document_id == "jersey_city_ldo"
    assert output.documents[0].source_role == "primary"
    assert output.unresolved_document_requirements == []
    assert output.documents[0].text_retrieval_available is True


def test_agent_tool_resolves_jackson_hill_primary_document() -> None:
    output = AgentTools().get_regulatory_documents(
        GetRegulatoryDocumentsToolInput(
            property_record=_property("127-129 Warner Ave, Jersey City, NJ"),
            zoning_context=ZoningRecord(
                redevelopment_plan="Jackson Hill",
                subdistrict="Neighborhood Mixed Use",
            ),
        )
    )
    assert output.documents[0].document_id == "jackson_hill_rdp"
    assert output.documents[0].priority == 1
    assert output.documents[0].text_retrieval_available is True


def test_orchestrator_resolves_and_uses_ready_base_document_without_rdp() -> None:
    calls: list[str] = []
    dependencies = replace(
        _dependencies(calls), resolve_documents=resolve_applicable_documents
    )
    result = run_feasibility_analysis(
        AgentRunRequest(address="1 Test Street"),
        tools=AgentTools(dependencies),
        run_id="phase13-base",
    )
    assert result.regulatory_documents is not None
    assert result.regulatory_documents.documents[0].document_id == "jersey_city_ldo"
    assert result.regulatory_documents.applicable_document_resolution is not None
    assert "text_retrieval_unavailable:jersey_city_ldo" not in result.unresolved_inputs
    assert "extract_development_rules" in calls


def test_retrieval_filters_to_all_and_only_allowed_document_ids() -> None:
    allowed = ["jackson_hill_rdp", "jersey_city_ldo"]
    results = search_chunks(
        query="maximum building height",
        allowed_document_ids=allowed,
        top_k=10,
    )
    assert results
    assert {item["document_id"] for item in results} <= set(allowed)
    ldo_results = search_chunks(
        query="maximum building height",
        allowed_document_ids=["jersey_city_ldo"],
        top_k=10,
    )
    assert ldo_results
    assert {item["document_id"] for item in ldo_results} == {"jersey_city_ldo"}


def test_question_bundle_preserves_applicable_ids_priority_and_traceability() -> None:
    bundle = retrieve_question_bundle(
        user_question="What development standards apply?",
        zone_name="Neighborhood Mixed Use",
        document_package={
            "primary_document": {
                "document_id": "jackson_hill_rdp",
                "document_title": "Jackson Hill Redevelopment Plan",
                "priority": 1,
                "applicable_sections": ["Zone 1 - Neighborhood Mixed Use"],
            },
            "supplemental_documents": [],
            "amendments": [],
            "applicable_document_ids": [
                "jackson_hill_rdp", "jersey_city_ldo", "jersey_city_zoning_map"
            ],
            "unavailable_for_text_retrieval": [
                "jersey_city_ldo", "jersey_city_zoning_map"
            ],
        },
    )
    assert bundle["applicable_document_ids"] == [
        "jackson_hill_rdp", "jersey_city_ldo", "jersey_city_zoning_map"
    ]
    assert bundle["unavailable_for_text_retrieval"] == [
        "jersey_city_ldo", "jersey_city_zoning_map"
    ]
    evidence = [item for check in bundle["checks"] for item in check["evidence"]]
    assert evidence
    assert {item["document_id"] for item in evidence} == {"jackson_hill_rdp"}
    assert {item["document_priority"] for item in evidence} == {1}


@pytest.mark.parametrize(
    ("address", "zoning", "expected_primary"),
    [
        (
            "285 Liberty Ave, Jersey City, NJ",
            ZoningRecord(base_zone="R-1"),
            "jersey_city_ldo",
        ),
        (
            "127-129 Warner Ave, Jersey City, NJ",
            ZoningRecord(
                redevelopment_plan="Jackson Hill Redevelopment Plan",
                subdistrict="Zone 1 - Neighborhood Mixed Use",
            ),
            "jackson_hill_rdp",
        ),
        (
            "2859 Kennedy Blvd, Jersey City, NJ",
            ZoningRecord(
                redevelopment_plan="Journal Square 2060 Redevelopment Plan",
                subdistrict="Zone 3 - Commercial Center",
            ),
            "journal_square_2060_rdp",
        ),
        (
            "R-3 deterministic fixture, Jersey City, NJ",
            ZoningRecord(base_zone="R-3"),
            "jersey_city_ldo",
        ),
    ],
)
def test_audited_address_contexts_have_non_empty_applicable_documents(
    address: str,
    zoning: ZoningRecord,
    expected_primary: str,
) -> None:
    result = resolve_applicable_documents(
        property_record=_property(address), zoning_record=zoning
    )
    assert result.applicable_documents
    assert result.applicable_documents[0].document_id == expected_primary
    assert result.applicable_documents[0].priority == 1
