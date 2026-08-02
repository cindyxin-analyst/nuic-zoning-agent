from __future__ import annotations

from datetime import date
from enum import Enum
import re
from urllib.parse import parse_qs, urlparse

from pydantic import BaseModel, ConfigDict

from src.external_sources.models import (
    ExternalDataSource,
    ExternalSourceAccessType,
    ExternalSourceAutomationStatus,
    ExternalSourceAuthority,
    ExternalSourceLifecycle,
)


class RegistryValidationCode(str, Enum):
    DUPLICATE_SOURCE_ID = "DUPLICATE_SOURCE_ID"
    DUPLICATE_CANONICAL_URL = "DUPLICATE_CANONICAL_URL"
    DUPLICATE_DISPLAY_ORDER = "DUPLICATE_DISPLAY_ORDER"
    INVALID_SOURCE_ID = "INVALID_SOURCE_ID"
    INVALID_SCHEME = "INVALID_SCHEME"
    HOSTNAME_NOT_ALLOWED = "HOSTNAME_NOT_ALLOWED"
    CREDENTIAL_IN_URL = "CREDENTIAL_IN_URL"
    CRLF_DETECTED = "CRLF_DETECTED"
    UNSAFE_REDIRECT_PARAMETER = "UNSAFE_REDIRECT_PARAMETER"
    INVALID_ACCESS_CONFIGURATION = "INVALID_ACCESS_CONFIGURATION"
    MISSING_DEPRECATION_REASON = "MISSING_DEPRECATION_REASON"
    INVALID_REVIEW_DATE = "INVALID_REVIEW_DATE"
    INVALID_REVIEW_INTERVAL = "INVALID_REVIEW_INTERVAL"
    LINK_ONLY_PARAMETER_INJECTION = "LINK_ONLY_PARAMETER_INJECTION"
    INVALID_AUTHORITY_CONFIGURATION = "INVALID_AUTHORITY_CONFIGURATION"
    REQUIRED_FIXED_QUERY_MISSING = "REQUIRED_FIXED_QUERY_MISSING"


class RegistryValidationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: RegistryValidationCode
    source_id: str | None = None
    message: str


class ExternalSourceRegistryConfigurationError(ValueError):
    def __init__(self, issues: list[RegistryValidationIssue]) -> None:
        self.issues = issues
        super().__init__("; ".join(f"{item.code.value}:{item.source_id}" for item in issues))


def _hostname_allowed(hostname: str | None, allowed: tuple[str, ...]) -> bool:
    if not hostname:
        return False
    normalized = hostname.casefold().rstrip(".")
    for rule in allowed:
        rule = rule.casefold().rstrip(".")
        if rule.startswith("*.") and normalized.endswith(rule[1:]):
            return True
        if normalized == rule:
            return True
    return False


def validate_registry(
    sources: tuple[ExternalDataSource, ...] | list[ExternalDataSource],
    *,
    as_of: date | None = None,
) -> list[RegistryValidationIssue]:
    today = as_of or date.today()
    issues: list[RegistryValidationIssue] = []
    ids, urls, orders = {}, {}, {}
    for source in sources:
        ids.setdefault(source.source_id, []).append(source)
        canonical = str(source.canonical_url or source.base_url)
        urls.setdefault(canonical, []).append(source)
        orders.setdefault(source.display_order, []).append(source)
        parsed = urlparse(canonical)
        if not re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)*", source.source_id):
            issues.append(_issue(
                "INVALID_SOURCE_ID", source,
                "source_id must be stable lowercase snake_case.",
            ))
        if parsed.scheme != "https":
            issues.append(_issue("INVALID_SCHEME", source, "Canonical URL must use HTTPS."))
        if not _hostname_allowed(parsed.hostname, source.allowed_hostnames):
            issues.append(_issue("HOSTNAME_NOT_ALLOWED", source, "Canonical hostname is not allowed."))
        if parsed.username or parsed.password:
            issues.append(_issue("CREDENTIAL_IN_URL", source, "Credentials are forbidden in URLs."))
        if any(value in canonical for value in ("\r", "\n", "%0d", "%0a", "%0D", "%0A")):
            issues.append(_issue("CRLF_DETECTED", source, "CRLF is forbidden in URLs."))
        query = parse_qs(parsed.query, keep_blank_values=True)
        if set(key.casefold() for key in query) & {
            "redirect", "redirect_url", "return_url", "returnto", "continue", "next",
        }:
            issues.append(_issue(
                "UNSAFE_REDIRECT_PARAMETER", source,
                "Redirect-like query parameters require explicit governance.",
            ))
        if source.automation_status is ExternalSourceAutomationStatus.LINK_ONLY and (
            source.url_template or source.supported_parameters
        ):
            issues.append(_issue(
                "LINK_ONLY_PARAMETER_INJECTION", source,
                "Link-only sources cannot accept property parameters.",
            ))
        if source.requires_login and source.access_type is not ExternalSourceAccessType.LOGIN_REQUIRED:
            issues.append(_issue(
                "INVALID_ACCESS_CONFIGURATION", source,
                "requires_login needs login_required access type.",
            ))
        if source.account_may_be_required and source.access_type is not ExternalSourceAccessType.MIXED:
            issues.append(_issue(
                "INVALID_ACCESS_CONFIGURATION", source,
                "account_may_be_required needs mixed access type.",
            ))
        if (
            (not source.enabled or source.lifecycle in {
                ExternalSourceLifecycle.DISABLED, ExternalSourceLifecycle.DEPRECATED,
            })
            and not (source.deprecation_reason or source.review_notes)
        ):
            issues.append(_issue(
                "MISSING_DEPRECATION_REASON", source,
                "Disabled/deprecated sources require a reason or review note.",
            ))
        if source.last_verified_on and source.last_verified_on > today:
            issues.append(_issue(
                "INVALID_REVIEW_DATE", source, "last_verified_on cannot be in the future."
            ))
        if source.review_interval_days is not None and source.review_interval_days <= 0:
            issues.append(_issue(
                "INVALID_REVIEW_INTERVAL", source, "Review interval must be positive."
            ))
        if source.authority_level not in {
            ExternalSourceAuthority.OFFICIAL_RESEARCH_SOURCE,
            ExternalSourceAuthority.THIRD_PARTY_RESEARCH_ONLY,
        }:
            issues.append(_issue(
                "INVALID_AUTHORITY_CONFIGURATION", source,
                "External tools cannot be zoning evidence authorities.",
            ))
        if source.source_id == "hudson_county_tax_records":
            if query.get("district") != ["0901"] or query.get("ms_user") != ["ctb09"]:
                issues.append(_issue(
                    "REQUIRED_FIXED_QUERY_MISSING", source,
                    "Hudson tax fixed query parameters must be preserved.",
                ))
    for source_id, values in ids.items():
        if len(values) > 1:
            issues.append(RegistryValidationIssue(
                code=RegistryValidationCode.DUPLICATE_SOURCE_ID,
                source_id=source_id, message="source_id must be unique.",
            ))
    for canonical, values in urls.items():
        if len(values) > 1:
            issues.append(RegistryValidationIssue(
                code=RegistryValidationCode.DUPLICATE_CANONICAL_URL,
                source_id=",".join(item.source_id for item in values),
                message="Canonical URLs must be unique.",
            ))
    for order, values in orders.items():
        if len(values) > 1:
            issues.append(RegistryValidationIssue(
                code=RegistryValidationCode.DUPLICATE_DISPLAY_ORDER,
                source_id=",".join(item.source_id for item in values),
                message=f"display_order {order} is duplicated.",
            ))
    return issues


def assert_valid_registry(sources) -> None:
    issues = validate_registry(sources)
    if issues:
        raise ExternalSourceRegistryConfigurationError(issues)


def _issue(code: str, source: ExternalDataSource, message: str) -> RegistryValidationIssue:
    return RegistryValidationIssue(
        code=RegistryValidationCode(code), source_id=source.source_id, message=message
    )
