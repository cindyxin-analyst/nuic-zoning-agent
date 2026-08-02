import pytest

from src.document_resolver import (
    RegistryLookupError,
    get_binding,
    load_registry,
    normalize_lookup_key,
)


def test_registry_loads_successfully():
    registry = load_registry()

    assert "documents" in registry
    assert "bindings" in registry
    assert "aliases" in registry
    assert "jersey_city_ldo" in registry["documents"]
    assert "jersey_city_zoning_map" in registry["documents"]
    assert "jackson_hill_rdp" in registry["documents"]
    assert registry["bindings"]["base_zones"]["r-3"]["primary_document_id"] == "jersey_city_ldo"


def test_normalize_lookup_key():
    assert normalize_lookup_key(" R-1 ") == "r-1"

    assert (
        normalize_lookup_key(
            "Jackson   Hill Redevelopment Plan"
        )
        == "jackson hill redevelopment plan"
    )


def test_redevelopment_plan_alias():
    registry = load_registry()

    binding = get_binding(
        registry,
        "redevelopment_plans",
        "Jackson Hill",
    )

    assert (
        binding["primary_document_id"]
        == "jackson_hill_rdp"
    )


def test_unknown_zone_raises_error():
    registry = load_registry()

    with pytest.raises(RegistryLookupError):
        get_binding(
            registry,
            "base_zones",
            "UNKNOWN-ZONE",
        )
