import pytest
from copy import deepcopy

from src.document_resolver import (
    RegistryLookupError,
    get_applicable_documents,
    resolve_documents_for_zoning_result,
    resolve_applicable_documents,
    load_registry,
    IncompleteZoningContextError,
    UnknownRedevelopmentPlanError,
)
from src.schemas.documents import DocumentType
from src.schemas.property import PropertyRecord, ZoningRecord


def _property(address: str = "1 Test Street, Jersey City, NJ") -> PropertyRecord:
    return PropertyRecord(normalized_address=address, source_name="Deterministic fixture")


def _resolve(**zoning):
    return resolve_applicable_documents(
        property_record=_property(),
        zoning_record=ZoningRecord(**zoning),
    )
def test_case_a_base_zoning_r1():
    result = get_applicable_documents(
        redevelopment_plan=None,
        base_zone="R-1",
        overlays=[],
    )

    assert (
        result["primary_document"]["document_id"]
        == "jersey_city_ldo"
    )

    assert result["supplemental_documents"] == []
    assert result["amendments"] == []


def test_case_b_jackson_hill():
    result = get_applicable_documents(
        redevelopment_plan="Jackson Hill Redevelopment Plan",
        base_zone=None,
        overlays=[],
    )

    assert (
        result["primary_document"]["document_id"]
        == "jackson_hill_rdp"
    )

    supplemental_ids = {
        document["document_id"]
        for document in result["supplemental_documents"]
    }

    amendment_ids = {
        document["document_id"]
        for document in result["amendments"]
    }

    assert "jersey_city_ldo" in supplemental_ids
    assert "jackson_hill_p2023_0090" in amendment_ids


def test_case_c_journal_square():
    result = get_applicable_documents(
        redevelopment_plan=(
            "Journal Square 2060 Redevelopment Plan"
        ),
        base_zone=None,
        overlays=[],
    )

    assert (
        result["primary_document"]["document_id"]
        == "journal_square_2060_rdp"
    )

    assert (
    "Zone 3 - Commercial Center"
    in result["primary_document"]["applicable_sections"]
    )

def test_alias_resolution():
    result = get_applicable_documents(
        redevelopment_plan="Jackson Hill",
        base_zone=None,
        overlays=[],
    )

    assert (
        result["primary_document"]["document_id"]
        == "jackson_hill_rdp"
    )


def test_missing_zoning_context_raises_error():
    with pytest.raises(RegistryLookupError):
        get_applicable_documents(
            redevelopment_plan=None,
            base_zone=None,
            overlays=[],
        )


def test_unknown_redevelopment_plan_raises_error():
    with pytest.raises(RegistryLookupError):
        get_applicable_documents(
            redevelopment_plan="Imaginary Redevelopment Plan",
            base_zone=None,
            overlays=[],
        )

def test_phase4_result_can_be_resolved():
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

    supplemental_ids = {
        document["document_id"]
        for document in result[
            "supplemental_documents"
        ]
    }

    amendment_ids = {
        document["document_id"]
        for document in result["amendments"]
    }

    assert "jersey_city_ldo" in supplemental_ids

    assert (
        "jackson_hill_p2023_0090"
        in amendment_ids
    )


@pytest.mark.parametrize("zone", ["R-1", "R-3"])
def test_unified_base_zoning_resolution_is_non_empty(zone: str) -> None:
    result = _resolve(base_zone=zone)
    primary = result.applicable_documents[0]
    assert primary.document_id == "jersey_city_ldo"
    assert primary.document_type is DocumentType.BASE_ZONING_ORDINANCE
    assert primary.priority == 1
    assert zone in primary.applicability
    assert result.unavailable_for_text_retrieval == ["jersey_city_zoning_map"]
    assert result.applicable_documents[-1].document_id == "jersey_city_zoning_map"
    assert result.applicable_documents[-1].document_type is DocumentType.OFFICIAL_MAP


def test_unified_jackson_hill_plan_and_subdistrict_alias() -> None:
    result = _resolve(
        redevelopment_plan="Jackson Hill",
        subdistrict="Zone 1 - Neighborhood Mixed Use",
    )
    primary = result.applicable_documents[0]
    assert primary.document_id == "jackson_hill_rdp"
    assert primary.document_type is DocumentType.REDEVELOPMENT_PLAN
    assert primary.priority == 1
    assert "Jackson Hill" in primary.applicability
    assert "Neighborhood Mixed Use" in primary.applicability
    assert result.redevelopment_plan.internal_zone == "Neighborhood Mixed Use"


def test_registered_overlay_is_merged_without_duplicate_document_id() -> None:
    result = _resolve(base_zone="R-1", overlay_zones=["Restaurant Overlay Zone"])
    ids = [item.document_id for item in result.applicable_documents]
    assert ids == ["jersey_city_ldo", "jersey_city_zoning_map"]
    assert "Restaurant Overlay Zone" in result.applicable_documents[0].applicability
    assert len(ids) == len(set(ids))


def test_historic_document_can_be_added_from_registry_binding() -> None:
    registry = load_registry()
    historic = deepcopy(registry["documents"]["jersey_city_ldo"])
    historic["document_title"] = "Jersey City Historic Preservation Regulations"
    historic["document_type"] = "historic_district_regulation"
    registry["documents"]["historic_rules"] = historic
    registry["bindings"]["historic_districts"]["hamilton park historic district"] = {
        "primary_document_id": "historic_rules",
        "supplemental_document_ids": [],
        "amendment_ids": [],
        "applicable_sections": [],
    }
    result = resolve_applicable_documents(
        property_record=_property(),
        zoning_record=ZoningRecord(
            base_zone="R-1", historic_district="Hamilton Park Historic District"
        ),
        registry=registry,
    )
    historic_document = next(item for item in result.applicable_documents if item.document_id == "historic_rules")
    assert historic_document.document_type is DocumentType.HISTORIC_DISTRICT_REGULATION
    assert "Hamilton Park Historic District" in historic_document.applicability
    assert result.applicable_documents[0].document_id == "jersey_city_ldo"


def test_rdp_remains_primary_with_additional_context_diagnostic() -> None:
    result = _resolve(
        redevelopment_plan="Jackson Hill",
        subdistrict="Neighborhood Mixed Use",
        overlay_zones=["Unregistered Overlay"],
    )
    assert result.applicable_documents[0].document_id == "jackson_hill_rdp"
    assert result.applicable_documents[0].priority == 1
    assert result.unresolved_contexts == [
        "amendment_relationship:jackson_hill_p2023_0090",
        "overlay:Unregistered Overlay",
    ]


def test_unified_resolution_priority_is_stable_and_sequential() -> None:
    first = _resolve(redevelopment_plan="Jackson Hill", subdistrict="Neighborhood Mixed Use")
    second = _resolve(redevelopment_plan="Jackson Hill", subdistrict="Neighborhood Mixed Use")
    assert first.model_dump() == second.model_dump()
    assert [item.priority for item in first.applicable_documents] == list(
        range(1, len(first.applicable_documents) + 1)
    )


def test_unified_resolution_missing_context_and_unknown_plan_fail_closed() -> None:
    with pytest.raises(IncompleteZoningContextError):
        _resolve()
    with pytest.raises(UnknownRedevelopmentPlanError, match="Imaginary"):
        _resolve(redevelopment_plan="Imaginary Redevelopment Plan", base_zone="R-1")


def test_unified_resolution_serialization_contract() -> None:
    dumped = _resolve(base_zone="R-1").model_dump(mode="json")
    assert set(dumped) >= {
        "address", "base_zoning", "redevelopment_plan", "historic_district",
        "overlays", "applicable_documents",
    }
    assert set(dumped["applicable_documents"][0]) >= {
        "document_id", "document_type", "title", "applicability", "priority",
    }
