import pytest

from src.document_resolver import (
    RegistryLookupError,
    resolve_documents_for_zoning_result,
)


def test_phase4_jackson_hill_result():
    zoning_result = {
        "redevelopment_plan": (
            "Jackson Hill Redevelopment Plan"
        ),
        "base_zone": None,
        "overlays": [],
        "zone_name": (
        "Zone 1 - Neighborhood Mixed Use"
        ),
    }

    result = resolve_documents_for_zoning_result(
        zoning_result
    )

    assert (
        result["primary_document"]["document_id"]
        == "jackson_hill_rdp"
    )

    assert result["primary_document"][
    "applicable_sections"
    ] == [
    "Zone 1 - Neighborhood Mixed Use"
    ]

    supplemental_ids = {
        document["document_id"]
        for document
        in result["supplemental_documents"]
    }

    assert "jersey_city_ldo" in supplemental_ids

    amendment_ids = {
        document["document_id"]
        for document in result["amendments"]
    }

    assert (
        "jackson_hill_p2023_0090"
        in amendment_ids
    )


def test_phase4_base_zone_result():
    zoning_result = {
        "redevelopment_plan": None,
        "base_zone": "R-1",
        "overlays": [],
        "zone_name": None,
    }

    result = resolve_documents_for_zoning_result(
        zoning_result
    )

    assert (
        result["primary_document"]["document_id"]
        == "jersey_city_ldo"
    )

    assert result["amendments"] == []


def test_none_overlays_becomes_empty_list():
    zoning_result = {
        "redevelopment_plan": None,
        "base_zone": "R-1",
        "overlays": None,
        "zone_name": None,
    }

    result = resolve_documents_for_zoning_result(
        zoning_result
    )

    assert result["zoning_context"]["overlays"] == []


def test_single_overlay_string_becomes_list():
    zoning_result = {
        "redevelopment_plan": None,
        "base_zone": "R-1",
        "overlays": "Some Overlay",
        "zone_name": None,
    }

    with pytest.raises(RegistryLookupError):
        resolve_documents_for_zoning_result(
            zoning_result
        )


def test_missing_zoning_information():
    zoning_result = {
        "redevelopment_plan": None,
        "base_zone": None,
        "overlays": [],
        "zone_name": None,
    }

    with pytest.raises(RegistryLookupError):
        resolve_documents_for_zoning_result(
            zoning_result
        )


def test_invalid_zoning_result_type():
    with pytest.raises(TypeError):
        resolve_documents_for_zoning_result(
            "not a dictionary"
        )
