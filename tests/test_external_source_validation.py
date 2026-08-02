from datetime import date, timedelta

from src.external_sources.models import ExternalDataSource
from src.external_sources.registry import get_external_source_registry
from src.external_sources.validation import validate_registry


def _base():
    return get_external_source_registry()[0]


def _codes(items):
    return {item.code.value for item in validate_registry(tuple(items))}


def test_current_registry_is_valid():
    assert validate_registry(get_external_source_registry()) == []


def test_duplicate_ids_urls_and_orders_are_rejected():
    source = _base()
    duplicate = source.model_copy(update={"name": "Duplicate"})
    codes = _codes([source, duplicate])
    assert {
        "DUPLICATE_SOURCE_ID", "DUPLICATE_CANONICAL_URL",
        "DUPLICATE_DISPLAY_ORDER",
    } <= codes


def test_hostname_credentials_crlf_and_redirect_are_rejected():
    source = _base()
    hostile = source.model_copy(update={
        "canonical_url": "https://user:pass@evil.example/path?redirect=https://other.example/%0d",
        "allowed_hostnames": ("salesweb.civilview.com",),
    })
    codes = _codes([hostile])
    assert {
        "HOSTNAME_NOT_ALLOWED", "CREDENTIAL_IN_URL", "CRLF_DETECTED",
        "UNSAFE_REDIRECT_PARAMETER",
    } <= codes


def test_invalid_access_deprecation_and_review_date_are_rejected():
    source = _base().model_copy(update={
        "requires_login": True,
        "enabled": False,
        "lifecycle": "disabled",
        "deprecation_reason": None,
        "review_notes": None,
        "last_verified_on": date.today() + timedelta(days=1),
    })
    codes = _codes([source])
    assert {
        "INVALID_ACCESS_CONFIGURATION", "MISSING_DEPRECATION_REASON",
        "INVALID_REVIEW_DATE",
    } <= codes


def test_tax_fixed_parameters_are_governed_not_removed():
    tax = next(
        item for item in get_external_source_registry()
        if item.source_id == "hudson_county_tax_records"
    )
    broken = tax.model_copy(update={
        "base_url": "https://taxrecords-nj.com/pub/cgi/prc6.cgi?district=9999",
        "canonical_url": "https://taxrecords-nj.com/pub/cgi/prc6.cgi?district=9999",
    })
    assert "REQUIRED_FIXED_QUERY_MISSING" in _codes([broken])
