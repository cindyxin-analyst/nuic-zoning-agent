import pytest

from src.external_sources.registry import get_external_source_registry
from src.external_sources.service import get_property_research_links
from src.schemas.property import PropertyRecord


@pytest.mark.parametrize("record", [
    None,
    PropertyRecord(
        normalized_address="1 Main St", source_name="fixture",
    ),
    PropertyRecord(
        normalized_address="1 Main St", block="100", lot="2",
        source_name="fixture",
    ),
    PropertyRecord(
        normalized_address="1 Main St", block="100", lot="2",
        latitude=40.7, longitude=-74.1, source_name="fixture",
    ),
])
def test_incomplete_property_context_still_returns_all_link_only_entries(record):
    payload = get_property_research_links(record)
    registry = get_external_source_registry()
    assert [item.source_id for item in payload.links] == [
        item.source_id for item in registry
    ]
    assert [item.url for item in payload.links] == [
        str(item.base_url) for item in registry
    ]


def test_payload_is_minimal_and_not_supporting_evidence():
    payload = get_property_research_links(None).model_dump(mode="json")
    rendered = str(payload).casefold()
    assert "supporting_sources" not in rendered
    assert "confidence" not in rendered
    assert "validation" not in rendered
    assert "calculation" not in rendered
    assert "url_template" not in rendered
    assert "notes" not in rendered
