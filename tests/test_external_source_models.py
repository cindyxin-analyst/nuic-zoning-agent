import pytest
from pydantic import ValidationError

from src.external_sources.models import (
    ExternalDataSource, ExternalSourceAccessType,
    ExternalSourceAutomationStatus, ExternalSourceCategory,
)


def _source(**updates):
    payload = dict(
        source_id="test_source", name="Test", description="Description",
        purpose="Purpose", category=ExternalSourceCategory.OTHER,
        access_type=ExternalSourceAccessType.PUBLIC,
        base_url="https://example.com/",
    )
    payload.update(updates)
    return ExternalDataSource(**payload)


@pytest.mark.parametrize("url", [
    "http://example.com", "javascript:alert(1)", "data:text/plain,x",
    "file:///tmp/x", "ftp://example.com/x",
])
def test_base_url_requires_https(url):
    with pytest.raises(ValidationError):
        _source(base_url=url)


def test_supported_parameters_are_allowlisted():
    with pytest.raises(ValidationError, match="Unsupported property"):
        _source(
            automation_status="parameterized_link",
            supported_parameters=["password"],
            url_template="https://example.com/?q={password}",
        )


def test_link_only_forbids_templates_and_parameters():
    with pytest.raises(ValidationError, match="link_only"):
        _source(supported_parameters=["address"])
