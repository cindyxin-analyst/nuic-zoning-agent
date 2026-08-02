from src.external_sources.models import ExternalSourceAutomationStatus
from src.external_sources.registry import (
    get_external_source_registry, validate_external_source_registry,
)


EXPECTED = {
    "hudson_county_sheriff_sales", "hudson_official_records",
    "jersey_city_tyler_portal", "hudson_county_tax_records",
    "hudson_county_mls", "zillow", "streeteasy_jersey_city_rentals",
    "jersey_city_code_of_ordinances",
}


def test_registry_is_complete_unique_https_and_deterministic():
    sources = get_external_source_registry()
    assert {item.source_id for item in sources} == EXPECTED
    assert validate_external_source_registry(sources) == []
    assert all(str(item.base_url).startswith("https://") for item in sources)
    assert all(item.name and item.purpose for item in sources if item.enabled)
    assert all(
        item.automation_status is ExternalSourceAutomationStatus.LINK_ONLY
        for item in sources
    )
    assert list(sources) == sorted(
        sources, key=lambda item: (item.display_order, item.source_id)
    )


def test_login_and_cost_research_policy():
    by_id = {item.source_id: item for item in get_external_source_registry()}
    assert by_id["hudson_county_mls"].requires_login is True
    assert all(
        not item.requires_login
        for key, item in by_id.items() if key != "hudson_county_mls"
    )
    assert not any(item.category.value == "cost_research" for item in by_id.values())
