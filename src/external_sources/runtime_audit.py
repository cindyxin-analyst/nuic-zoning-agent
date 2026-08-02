from __future__ import annotations

import hashlib
import os
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ConfigDict

from src.external_sources.registry import (
    get_agency_source_registry,
    get_elevation_source_registry,
    get_financial_source_registry,
    get_gis_source_registry,
    get_planning_source_registry,
)
from src.integrations.gis.arcgis_client import ArcGISClient
from src.settings import get_settings

AuthMode = Literal[
    "none", "query_parameter", "bearer_header", "api_key_header",
    "basic", "provider_specific",
]

GIS_RUNTIME_SOURCES = {
    "fema_nfhl", "njdep_flood_hazard", "njdep_wetlands",
    "njdep_wetlands_transition", "njdep_waterfront", "njdep_coastal",
    "njdep_stormwater", "njdep_contaminated_sites",
    "njdep_groundwater_contamination", "jersey_city_local_historic",
    "nj_hpo_historic_resources",
}
PLANNING_RUNTIME_SOURCES = {
    "jersey_city_planning_board_applications",
    "jersey_city_zoning_board_applications",
}


class ExternalSourceRuntimeAuditRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    source_type: str
    enabled: bool
    required_for_startup: bool
    auth_mode: AuthMode
    credential_env_name: str | None = None
    credential_configured: bool
    masked_fingerprint: str | None = None
    base_domain_allowed: bool
    metadata_endpoint_reachable: bool | None = None
    layer_or_dataset_exists: bool | None = None
    field_mapping_valid: bool | None = None
    sample_query_succeeded: bool | None = None
    records_returned: int | None = None
    cache_status: str = "not_checked"
    last_success: str | None = None
    last_failure_category: str | None = None
    runtime_adapter_registered: bool
    attached_to_property_analysis: bool
    overall_status: str


def _masked_fingerprint(value: str) -> str | None:
    if not value:
        return None
    return hashlib.sha256(value.encode()).hexdigest()[-4:]


def _settings_env_names() -> set[str]:
    return {
        "HUD_API_TOKEN", "CENSUS_API_KEY", "LICENSED_MARKET_API_KEY",
    }


def _all_runtime_sources() -> list[tuple[str, Any]]:
    return [
        *(("gis", source) for source in get_gis_source_registry()),
        *(("planning", source) for source in get_planning_source_registry()),
        *(("agency", source) for source in get_agency_source_registry()),
        *(("financial", source) for source in get_financial_source_registry()),
        *(("elevation", source) for source in get_elevation_source_registry()),
    ]


def _static_record(category: str, source: Any) -> ExternalSourceRuntimeAuditRecord:
    credential_env = getattr(source, "credential_env", None)
    credential = os.environ.get(credential_env, "") if credential_env else ""
    auth_mode: AuthMode = getattr(source, "auth_mode", "none")
    configured = bool(credential) if credential_env else True
    url = str(
        getattr(source, "api_url", None)
        or getattr(source, "base_url", None)
        or ""
    )
    hostname = (urlparse(url).hostname or "").casefold()
    allowed = {item.casefold() for item in getattr(source, "allowed_domains", ())}
    adapter = (
        source.source_id in GIS_RUNTIME_SOURCES
        or source.source_id in PLANNING_RUNTIME_SOURCES
        or source.source_id == "internal_financial_assumptions"
        or category == "agency"
    )
    configuration_issue = bool(
        credential_env
        and credential_env not in _settings_env_names()
    )
    status = (
        "Source Disabled" if not source.enabled
        else "Source Not Configured" if auth_mode != "none" and not configured
        else "Configuration Invalid" if configuration_issue or (hostname and hostname not in allowed)
        else "Configured"
    )
    return ExternalSourceRuntimeAuditRecord(
        source_id=source.source_id,
        source_type=str(getattr(source, "source_type", category)),
        enabled=source.enabled,
        required_for_startup=getattr(source, "required_for_startup", False),
        auth_mode=auth_mode,
        credential_env_name=credential_env,
        credential_configured=configured,
        masked_fingerprint=_masked_fingerprint(credential),
        base_domain_allowed=not hostname or hostname in allowed,
        runtime_adapter_registered=adapter,
        attached_to_property_analysis=(
            source.source_id in GIS_RUNTIME_SOURCES
            or source.source_id in PLANNING_RUNTIME_SOURCES
            or source.source_id == "internal_financial_assumptions"
            or category == "agency"
        ),
        overall_status=status,
    )


def _live_validate(record: ExternalSourceRuntimeAuditRecord, source: Any) -> None:
    if record.overall_status != "Configured":
        return
    try:
        if hasattr(source, "layer_id"):
            metadata = ArcGISClient().query_layer_metadata(source.source_id)
            fields = metadata.get("fields")
            record.metadata_endpoint_reachable = True
            record.layer_or_dataset_exists = bool(metadata.get("name") and metadata.get("geometryType"))
            record.field_mapping_valid = isinstance(fields, list) and bool(fields)
            record.sample_query_succeeded = (
                record.layer_or_dataset_exists and record.field_mapping_valid
            )
            record.records_returned = 0
        else:
            url = str(getattr(source, "api_url", None) or getattr(source, "base_url", ""))
            if not url:
                record.overall_status = "Configured"
                return
            response = httpx.get(url, timeout=10, follow_redirects=False)
            record.metadata_endpoint_reachable = response.status_code < 500
            record.layer_or_dataset_exists = response.status_code != 404
            record.field_mapping_valid = None
            record.sample_query_succeeded = None
        record.overall_status = (
            "Ready"
            if record.metadata_endpoint_reachable
            and record.layer_or_dataset_exists
            and record.field_mapping_valid is not False
            else "SOURCE_FIELD_MAPPING_INVALID"
            if record.field_mapping_valid is False
            else "Source Unavailable"
        )
    except Exception as exc:
        record.metadata_endpoint_reachable = False
        record.overall_status = "Source Unavailable"
        record.last_failure_category = type(exc).__name__


def audit_external_source_runtime(
    *, live: bool = False, source_id: str | None = None,
) -> list[ExternalSourceRuntimeAuditRecord]:
    get_settings()  # shared Streamlit/API environment boundary, including local .env
    if live and os.environ.get("RUN_LIVE_NETWORK_TESTS") != "1":
        raise RuntimeError("Live audit requires RUN_LIVE_NETWORK_TESTS=1.")
    records: list[ExternalSourceRuntimeAuditRecord] = []
    for category, source in _all_runtime_sources():
        if source_id and source.source_id != source_id:
            continue
        record = _static_record(category, source)
        if live:
            _live_validate(record, source)
        records.append(record)
    return records
