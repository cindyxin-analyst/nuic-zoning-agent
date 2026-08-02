from __future__ import annotations

from datetime import date
import os
import socket
import ssl
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from pydantic import BaseModel, ConfigDict

from src.external_sources.models import ExternalDataSource
from src.external_sources.validation import validate_registry


class ExternalSourceAuditRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    category: str
    hostname: str
    enabled: bool
    lifecycle_status: str
    last_verified_on: date | None
    review_overdue: bool
    live_status: str | None = None


class ExternalSourceAuditReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    static_valid: bool
    validation_issues: list[dict[str, Any]]
    live_audit_run: bool
    sources: list[ExternalSourceAuditRecord]


def audit_external_sources(
    sources: tuple[ExternalDataSource, ...],
    *,
    live: bool = False,
    as_of: date | None = None,
    timeout_seconds: float = 5.0,
) -> ExternalSourceAuditReport:
    if live and os.getenv("RUN_EXTERNAL_LINK_AUDIT") != "1":
        raise RuntimeError("Live audit requires RUN_EXTERNAL_LINK_AUDIT=1.")
    today = as_of or date.today()
    issues = validate_registry(sources, as_of=today)
    records = []
    for source in sources:
        status = source.lifecycle_status(as_of=today)
        live_status = _audit_live(source, timeout_seconds) if live else None
        records.append(ExternalSourceAuditRecord(
            source_id=source.source_id,
            category=source.category.value,
            hostname=urlparse(str(source.canonical_url)).hostname or "",
            enabled=source.enabled,
            lifecycle_status=status,
            last_verified_on=source.last_verified_on,
            review_overdue=status == "review_required",
            live_status=live_status,
        ))
    return ExternalSourceAuditReport(
        static_valid=not issues,
        validation_issues=[item.model_dump(mode="json") for item in issues],
        live_audit_run=live,
        sources=records,
    )


def _audit_live(source: ExternalDataSource, timeout: float) -> str:
    current = str(source.canonical_url)
    allowed = set(item.casefold() for item in source.allowed_hostnames)
    try:
        for redirect_count in range(4):
            response = httpx.get(
                current, timeout=timeout, follow_redirects=False,
                headers={"User-Agent": "NUIC-External-Source-Audit/1"},
            )
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location or redirect_count == 3:
                    return "server_error"
                candidate = urljoin(current, location)
                parsed = urlparse(candidate)
                if parsed.scheme != "https" or (parsed.hostname or "").casefold() not in allowed:
                    return "unexpected_host_redirect"
                current = candidate
                continue
            if response.status_code in {401, 403}:
                return "protected_or_login_required"
            if response.status_code == 429:
                return "rate_limited"
            if response.status_code == 404:
                return "not_found"
            if response.status_code >= 500:
                return "server_error"
            return "redirected_to_allowed_host" if redirect_count else "reachable"
    except httpx.TimeoutException:
        return "timeout"
    except httpx.ConnectError as exc:
        cause = exc.__cause__
        if isinstance(cause, socket.gaierror):
            return "dns_failure"
        if isinstance(cause, ssl.SSLError):
            return "tls_failure"
        return "dns_failure"
    except httpx.HTTPError:
        return "server_error"
    return "server_error"


def external_tool_telemetry_event(source: ExternalDataSource) -> dict[str, str]:
    """Privacy-minimal event. No property context or destination URL is accepted."""
    return {
        "event": "external_research_tool_opened",
        "source_id": source.source_id,
        "category": source.category.value,
    }
