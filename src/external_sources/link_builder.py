from __future__ import annotations

from string import Formatter
from urllib.parse import quote_plus, urlparse

from src.external_sources.models import (
    ExternalDataSource,
    ExternalSourceAutomationStatus,
    ExternalSourcePropertyContext,
)


def build_external_source_link(
    source: ExternalDataSource,
    context: ExternalSourcePropertyContext,
) -> str:
    base = str(source.base_url)
    if source.automation_status is not ExternalSourceAutomationStatus.PARAMETERIZED_LINK:
        return base
    if not source.url_template:
        return base
    try:
        placeholders = {
            field_name
            for _, field_name, _, _ in Formatter().parse(source.url_template)
            if field_name
        }
        if not placeholders <= set(source.supported_parameters):
            return base
        raw = context.model_dump()
        raw["coordinates"] = context.coordinates
        if any(raw.get(name) in {None, ""} for name in placeholders):
            return base
        encoded = {name: quote_plus(str(raw[name]), safe="") for name in placeholders}
        candidate = source.url_template.format_map(encoded)
        parsed, base_parsed = urlparse(candidate), urlparse(base)
        if (
            parsed.scheme != "https"
            or parsed.hostname != base_parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or "\r" in candidate
            or "\n" in candidate
        ):
            return base
        return candidate
    except (KeyError, ValueError):
        return base
