from urllib.parse import parse_qs, urlparse

from src.external_sources.link_builder import build_external_source_link
from src.external_sources.models import (
    ExternalDataSource, ExternalSourcePropertyContext,
)
from src.external_sources.registry import get_external_source_registry


CONTEXT = ExternalSourcePropertyContext(
    address="1 Main St?evil=1\r\nX-Test: yes",
    normalized_address="1 Main Street",
    block="100", lot="2", latitude=40.7, longitude=-74.1,
)


def test_all_phase22_sources_return_exact_base_url_without_property_parameters():
    for source in get_external_source_registry():
        assert build_external_source_link(source, CONTEXT) == str(source.base_url)
    tax = next(
        item for item in get_external_source_registry()
        if item.source_id == "hudson_county_tax_records"
    )
    assert parse_qs(urlparse(build_external_source_link(tax, CONTEXT)).query) == {
        "district": ["0901"], "ms_user": ["ctb09"],
    }


def _parameterized(template):
    return ExternalDataSource(
        source_id="verified_test", name="Verified", description="Test",
        purpose="Test", category="other", access_type="public",
        supported_parameters=["address"],
        base_url="https://example.com/search?fixed=1",
        url_template=template,
        automation_status="parameterized_link",
    )


def test_verified_template_encodes_user_input_and_preserves_host_scheme():
    source = _parameterized("https://example.com/search?fixed=1&q={address}")
    result = build_external_source_link(source, CONTEXT)
    parsed = urlparse(result)
    assert parsed.scheme == "https"
    assert parsed.hostname == "example.com"
    assert parse_qs(parsed.query) == {
        "fixed": ["1"], "q": ["1 Main St?evil=1\r\nX-Test: yes"],
    }
    assert "\r" not in result and "\n" not in result


def test_open_redirect_or_scheme_in_template_falls_back():
    for template in (
        "javascript:{address}",
        "data:text/plain,{address}",
        "file:///{address}",
        "ftp://example.com/{address}",
        "https://{address}.evil.example/",
    ):
        source = _parameterized(template)
        assert build_external_source_link(source, CONTEXT) == str(source.base_url)


def test_missing_template_parameter_falls_back_without_error():
    source = ExternalDataSource(
        source_id="verified_lot", name="Verified", description="Test",
        purpose="Test", category="other", access_type="public",
        supported_parameters=["lot"],
        base_url="https://example.com/",
        url_template="https://example.com/?lot={lot}",
        automation_status="parameterized_link",
    )
    assert build_external_source_link(
        source, ExternalSourcePropertyContext()
    ) == str(source.base_url)
