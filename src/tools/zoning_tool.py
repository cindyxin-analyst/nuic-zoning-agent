from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

from src.schemas.property import ZoningRecord
from src.schemas.regulatory_routing import (
    BaseZoningResult,
    SpatialFeatureMatch,
    SpatialQueryStatus,
    SpatialRestrictionResult,
    ZoneIntersection,
)
from src.services.geometry import (
    get_representative_point,
)

load_dotenv()


REQUEST_TIMEOUT_SECONDS = 30

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ZONING_REGISTRY_FILE = (
    PROJECT_ROOT / "data" / "zoning_registry.json"
)


BASE_ZONE_FIELD = "ZONE"
BASE_REPLAN_FIELD = "REPLAN"

REDEVELOPMENT_PLAN_FIELD = "RDP_NAME"
REDEVELOPMENT_ZONE_FIELD = "ZONES"

HISTORIC_DISTRICT_FIELD = "Name"


OVERLAY_LAYER_CONFIGS = [
    {
        "name": "Restaurant Overlay Zone",
        "env_name": "JC_RESTAURANT_OVERLAY_LAYER_URL",
    },
    {
        "name": "RiverView Arts District Overlay",
        "env_name": "JC_RIVERVIEW_ARTS_OVERLAY_LAYER_URL",
    },
    {
        "name": "Palisade Preservation Overlay",
        "env_name": (
            "JC_PALISADE_PRESERVATION_OVERLAY_LAYER_URL"
        ),
    },
]



class ZoningResolutionError(RuntimeError):
    """Raised when zoning cannot be resolved."""


def _load_registry() -> dict[str, Any]:
    """
    Load the zoning registry.

    Returns an empty backward-compatible structure when the registry
    file does not exist.
    """
    from src.runtime_environment import runtime_project_root
    registry_file = runtime_project_root() / "data" / "zoning_registry.json"
    if not registry_file.exists():
        return {
            "plan_aliases": {},
            "subdistrict_aliases": {},
            "aliases": {
                "redevelopment_plans": {},
                "base_zones": {},
                "overlays": {},
            },
            "bindings": {
                "redevelopment_plans": {},
                "base_zones": {},
                "overlays": {},
            },
            "documents": {},
        }

    try:
        with registry_file.open(
            "r",
            encoding="utf-8",
        ) as file:
            registry = json.load(file)
    except json.JSONDecodeError as exc:
        raise ZoningResolutionError(
            "The zoning registry contains invalid JSON: "
            f"{ZONING_REGISTRY_FILE}"
        ) from exc

    if not isinstance(registry, dict):
        raise ZoningResolutionError(
            "The zoning registry must contain a JSON object."
        )

    return registry


def _normalize_key(value: str) -> str:
    """
    Normalize a registry lookup value.

    Normalization includes:
    - stripping leading and trailing whitespace;
    - converting text to uppercase;
    - collapsing repeated whitespace;
    - treating hyphen, en dash, and em dash as equivalent.
    """
    normalized = value.strip().upper()

    normalized = (
        normalized
        .replace("–", "-")
        .replace("—", "-")
    )

    return " ".join(normalized.split())


def _normalize_alias_mapping(
    aliases: dict[str, Any],
) -> dict[str, Any]:
    """
    Normalize all keys in an alias mapping.

    This allows registry keys to be stored in uppercase, lowercase,
    or mixed case without affecting lookup behavior.
    """
    return {
        _normalize_key(str(key)): value
        for key, value in aliases.items()
    }


def _normalize_plan_name(
    raw_plan_name: str | None,
    registry: dict[str, Any],
) -> str | None:
    """
    Convert an ArcGIS redevelopment-plan value into its canonical
    display name.

    First checks the backward-compatible top-level `plan_aliases`.
    If no legacy alias is found, it attempts to resolve the newer
    Phase 5 registry structure.
    """
    if raw_plan_name is None:
        return None

    cleaned_plan_name = raw_plan_name.strip()

    if not cleaned_plan_name:
        return None

    lookup_key = _normalize_key(cleaned_plan_name)

    # --------------------------------------------------
    # Legacy Phase 4 alias structure
    # --------------------------------------------------

    legacy_aliases = registry.get(
        "plan_aliases",
        {},
    )

    if isinstance(legacy_aliases, dict):
        normalized_legacy_aliases = (
            _normalize_alias_mapping(legacy_aliases)
        )

        legacy_result = normalized_legacy_aliases.get(
            lookup_key
        )

        if legacy_result:
            return str(legacy_result).strip()

    # --------------------------------------------------
    # New Phase 5 alias structure
    # --------------------------------------------------

    aliases_section = registry.get("aliases", {})

    if isinstance(aliases_section, dict):
        modern_aliases = aliases_section.get(
            "redevelopment_plans",
            {},
        )
    else:
        modern_aliases = {}

    if not isinstance(modern_aliases, dict):
        modern_aliases = {}

    normalized_modern_aliases = (
        _normalize_alias_mapping(modern_aliases)
    )

    canonical_binding_name = normalized_modern_aliases.get(
        lookup_key
    )

    if canonical_binding_name is None:
        canonical_binding_name = cleaned_plan_name

    # Use the canonical binding to locate the official document title.
    bindings_section = registry.get("bindings", {})

    if isinstance(bindings_section, dict):
        redevelopment_bindings = bindings_section.get(
            "redevelopment_plans",
            {},
        )
    else:
        redevelopment_bindings = {}

    if not isinstance(redevelopment_bindings, dict):
        redevelopment_bindings = {}

    normalized_bindings = {
        _normalize_key(str(binding_name)): binding
        for binding_name, binding
        in redevelopment_bindings.items()
    }

    binding = normalized_bindings.get(
        _normalize_key(str(canonical_binding_name))
    )

    if isinstance(binding, dict):
        document_id = binding.get("primary_document_id")

        documents = registry.get("documents", {})

        if (
            document_id
            and isinstance(documents, dict)
            and document_id in documents
        ):
            document = documents[document_id]

            if isinstance(document, dict):
                document_title = document.get(
                    "document_title"
                )

                if document_title:
                    return str(document_title).strip()

    # If the new registry cannot provide a display title,
    # preserve the original ArcGIS value.
    return cleaned_plan_name


def _normalize_subdistrict_display(
    value: str,
) -> str:
    """
    Normalize a subdistrict label for stable storage and comparison.

    All zoning identifiers use a standard ASCII hyphen:

        Zone 1 - Neighborhood Mixed Use
    """
    normalized = (
        value.strip()
        .replace("–", "-")
        .replace("—", "-")
    )

    normalized = " ".join(normalized.split())

    zone_match = re.match(
        r"^zone\s+([A-Za-z0-9.]+)\s*-\s*(.+)$",
        normalized,
        flags=re.IGNORECASE,
    )

    if zone_match:
        zone_number = zone_match.group(1).strip()
        zone_name = zone_match.group(2).strip()

        return f"Zone {zone_number} - {zone_name}"

    return normalized


def _subdistrict_comparison_key(
    value: str,
) -> str:
    """
    Return a normalized key for matching a raw ArcGIS zone name
    against a full registry section label.

    Examples:
        "Neighborhood Mixed Use"
        -> "NEIGHBORHOOD MIXED USE"

        "Zone 1 - Neighborhood Mixed Use"
        -> "NEIGHBORHOOD MIXED USE"
    """
    normalized = _normalize_subdistrict_display(value)

    zone_match = re.match(
        r"^zone\s+[A-Za-z0-9.]+\s*-\s*(.+)$",
        normalized,
        flags=re.IGNORECASE,
    )

    if zone_match:
        normalized = zone_match.group(1).strip()

    return _normalize_key(normalized)


def _find_redevelopment_binding(
    redevelopment_plan: str,
    registry: dict[str, Any],
) -> dict[str, Any] | None:
    """
    Locate the Phase 5 redevelopment-plan binding.

    The lookup supports:
    - a direct binding-name match;
    - a modern redevelopment-plan alias;
    - matching through the primary document title.
    """
    bindings_section = registry.get("bindings", {})

    if not isinstance(bindings_section, dict):
        return None

    redevelopment_bindings = bindings_section.get(
        "redevelopment_plans",
        {},
    )

    if not isinstance(redevelopment_bindings, dict):
        return None

    normalized_bindings = {
        _normalize_key(str(binding_name)): binding
        for binding_name, binding
        in redevelopment_bindings.items()
        if isinstance(binding, dict)
    }

    plan_key = _normalize_key(redevelopment_plan)

    direct_binding = normalized_bindings.get(plan_key)

    if isinstance(direct_binding, dict):
        return direct_binding

    aliases_section = registry.get("aliases", {})

    if isinstance(aliases_section, dict):
        plan_aliases = aliases_section.get(
            "redevelopment_plans",
            {},
        )
    else:
        plan_aliases = {}

    if isinstance(plan_aliases, dict):
        normalized_plan_aliases = (
            _normalize_alias_mapping(plan_aliases)
        )

        canonical_binding_name = (
            normalized_plan_aliases.get(plan_key)
        )

        if canonical_binding_name is not None:
            alias_binding = normalized_bindings.get(
                _normalize_key(
                    str(canonical_binding_name)
                )
            )

            if isinstance(alias_binding, dict):
                return alias_binding

    documents = registry.get("documents", {})

    if not isinstance(documents, dict):
        documents = {}

    for binding in redevelopment_bindings.values():
        if not isinstance(binding, dict):
            continue

        primary_document_id = binding.get(
            "primary_document_id"
        )

        if not primary_document_id:
            continue

        document = documents.get(
            primary_document_id
        )

        if not isinstance(document, dict):
            continue

        document_title = document.get(
            "document_title"
        )

        if (
            document_title
            and _normalize_key(str(document_title))
            == plan_key
        ):
            return binding

    return None


def _normalize_subdistrict(
    raw_subdistrict: str | None,
    redevelopment_plan: str | None,
    registry: dict[str, Any],
) -> str | None:
    """
    Convert an ArcGIS redevelopment zone/subdistrict into its
    canonical display name.

    Resolution order:

    1. Legacy top-level ``subdistrict_aliases``.
    2. Optional modern ``aliases.subdistricts``.
    3. Phase 5 binding ``applicable_sections``.
    4. Cleaned ArcGIS value as a safe fallback.

    This allows an ArcGIS value such as:

        Neighborhood Mixed Use

    to resolve through the registry to:

        Zone 1 - Neighborhood Mixed Use
    """
    if raw_subdistrict is None:
        return None

    cleaned_subdistrict = (
        _normalize_subdistrict_display(
            str(raw_subdistrict)
        )
    )

    if not cleaned_subdistrict:
        return None

    if not redevelopment_plan:
        return cleaned_subdistrict

    lookup_key = _normalize_key(
        f"{redevelopment_plan}|{cleaned_subdistrict}"
    )

    # --------------------------------------------------
    # Legacy Phase 4 subdistrict aliases
    # --------------------------------------------------

    legacy_aliases = registry.get(
        "subdistrict_aliases",
        {},
    )

    if not isinstance(legacy_aliases, dict):
        legacy_aliases = {}

    normalized_legacy_aliases = (
        _normalize_alias_mapping(legacy_aliases)
    )

    canonical_subdistrict = (
        normalized_legacy_aliases.get(lookup_key)
    )

    if canonical_subdistrict:
        return _normalize_subdistrict_display(
            str(canonical_subdistrict)
        )

    # --------------------------------------------------
    # Optional modern aliases.subdistricts structure
    # --------------------------------------------------

    aliases_section = registry.get("aliases", {})

    if isinstance(aliases_section, dict):
        modern_subdistrict_aliases = (
            aliases_section.get(
                "subdistricts",
                {},
            )
        )
    else:
        modern_subdistrict_aliases = {}

    if isinstance(
        modern_subdistrict_aliases,
        dict,
    ):
        normalized_modern_aliases = (
            _normalize_alias_mapping(
                modern_subdistrict_aliases
            )
        )

        canonical_subdistrict = (
            normalized_modern_aliases.get(
                lookup_key
            )
        )

        if canonical_subdistrict:
            return _normalize_subdistrict_display(
                str(canonical_subdistrict)
            )

    # --------------------------------------------------
    # Phase 5 binding applicable_sections
    # --------------------------------------------------

    binding = _find_redevelopment_binding(
        redevelopment_plan=redevelopment_plan,
        registry=registry,
    )

    if isinstance(binding, dict):
        applicable_sections = binding.get(
            "applicable_sections",
            [],
        )

        if not isinstance(
            applicable_sections,
            list,
        ):
            applicable_sections = []

        raw_comparison_key = (
            _subdistrict_comparison_key(
                cleaned_subdistrict
            )
        )

        matching_sections: list[str] = []

        for section in applicable_sections:
            if not isinstance(section, str):
                continue

            canonical_section = (
                _normalize_subdistrict_display(
                    section
                )
            )

            if not canonical_section:
                continue

            full_section_key = _normalize_key(
                canonical_section
            )

            section_name_key = (
                _subdistrict_comparison_key(
                    canonical_section
                )
            )

            if (
                _normalize_key(cleaned_subdistrict)
                == full_section_key
                or raw_comparison_key
                == section_name_key
            ):
                if (
                    canonical_section
                    not in matching_sections
                ):
                    matching_sections.append(
                        canonical_section
                    )

        if len(matching_sections) == 1:
            return matching_sections[0]

    # Preserve a stable ASCII-hyphen value when the registry
    # cannot resolve a more specific canonical section.
    return cleaned_subdistrict

def _query_arcgis_layer(
    layer_url: str,
    latitude: float,
    longitude: float,
) -> list[dict[str, Any]]:
    """Query an ArcGIS feature layer using a point geometry."""
    query_url = f"{layer_url.rstrip('/')}/query"

    params = {
        "f": "json",
        "where": "1=1",
        "geometry": f"{longitude},{latitude}",
        "geometryType": "esriGeometryPoint",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "*",
        "returnGeometry": "false",
    }

    try:
        response = requests.get(
            query_url,
            params=params,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )

        response.raise_for_status()

    except requests.RequestException as exc:
        raise ZoningResolutionError(
            "ArcGIS zoning layer request failed: "
            f"{layer_url}"
        ) from exc

    try:
        payload = response.json()
    except requests.JSONDecodeError as exc:
        raise ZoningResolutionError(
            "ArcGIS zoning layer returned invalid JSON: "
            f"{layer_url}"
        ) from exc

    if "error" in payload:
        raise ZoningResolutionError(
            "ArcGIS zoning layer returned error: "
            f"{payload['error']}"
        )

    features = payload.get("features", [])

    if not isinstance(features, list):
        raise ZoningResolutionError(
            "ArcGIS zoning layer returned an invalid "
            f"features value: {layer_url}"
        )

    return [
        feature.get("attributes", {})
        for feature in features
        if isinstance(feature, dict)
        and isinstance(
            feature.get("attributes", {}),
            dict,
        )
    ]


def _query_optional_layer(
    env_name: str,
    latitude: float,
    longitude: float,
    warnings: list[str],
) -> list[dict[str, Any]]:
    """
    Query an optional ArcGIS layer configured through an environment
    variable.
    """
    layer_url = os.getenv(env_name)

    if not layer_url:
        warnings.append(
            f"{env_name} is not configured."
        )
        return []

    return _query_arcgis_layer(
        layer_url=layer_url,
        latitude=latitude,
        longitude=longitude,
    )


def _unique_non_empty_values(
    records: list[dict[str, Any]],
    field_name: str,
) -> list[str]:
    """Extract unique, non-empty field values from ArcGIS records."""
    values: list[str] = []

    for record in records:
        value = record.get(field_name)

        if value in (None, ""):
            continue

        clean_value = str(value).strip()

        if clean_value and clean_value not in values:
            values.append(clean_value)

    return values


def _resolve_single_value(
    values: list[str],
    label: str,
    warnings: list[str],
) -> str | None:
    """
    Resolve zero or one unique value.

    Multiple values are treated as ambiguous and produce a warning.
    """
    if len(values) == 0:
        return None

    if len(values) == 1:
        return values[0]

    warnings.append(
        f"Multiple {label} values found: {values}. "
        "Manual review required."
    )

    return None


def get_applicable_zoning(
    parcel_geometry: dict[str, Any],
) -> ZoningRecord:
    """
    Resolve the applicable zoning framework for a parcel geometry.

    This function does not use AI. It performs deterministic GIS
    layer queries and registry-based name normalization.
    """
    warnings: list[str] = []
    source_names: list[str] = []

    registry = _load_registry()

    latitude, longitude = get_representative_point(
        parcel_geometry
    )

    # --------------------------------------------------
    # Base Zoning Layer
    # --------------------------------------------------

    base_query_status = "unresolved"
    try:
        base_records = _query_optional_layer(
            env_name="JC_BASE_ZONING_LAYER_URL",
            latitude=latitude,
            longitude=longitude,
            warnings=warnings,
        )
        base_query_status = (
            "resolved" if base_records else
            "no_intersection" if os.getenv("JC_BASE_ZONING_LAYER_URL") else
            "query_failed"
        )
    except ZoningResolutionError as exc:
        base_records = []
        base_query_status = "query_failed"
        warnings.append(f"Base zoning query failed: {exc}")

    base_zone_raw = _resolve_single_value(
        _unique_non_empty_values(
            base_records,
            BASE_ZONE_FIELD,
        ),
        label="base zoning",
        warnings=warnings,
    )

    base_replan_raw = _resolve_single_value(
        _unique_non_empty_values(
            base_records,
            BASE_REPLAN_FIELD,
        ),
        label="base zoning REPLAN flag",
        warnings=warnings,
    )

    if base_records:
        source_names.append(
            "Jersey City Zoning Districts Layer"
        )

    # --------------------------------------------------
    # Redevelopment Plan Layer
    # --------------------------------------------------

    try:
        redevelopment_records = _query_optional_layer(
            env_name="JC_REDEVELOPMENT_PLAN_LAYER_URL",
            latitude=latitude,
            longitude=longitude,
            warnings=warnings,
        )
        redevelopment_query_status = (
            "resolved" if redevelopment_records else
            "not_detected" if os.getenv("JC_REDEVELOPMENT_PLAN_LAYER_URL") else
            "query_failed"
        )
    except ZoningResolutionError as exc:
        redevelopment_records = []
        redevelopment_query_status = "query_failed"
        warnings.append(f"Redevelopment-plan query failed: {exc}")

    redevelopment_plan_raw = _resolve_single_value(
        _unique_non_empty_values(
            redevelopment_records,
            REDEVELOPMENT_PLAN_FIELD,
        ),
        label="redevelopment plan",
        warnings=warnings,
    )

    redevelopment_zone_raw = _resolve_single_value(
        _unique_non_empty_values(
            redevelopment_records,
            REDEVELOPMENT_ZONE_FIELD,
        ),
        label="redevelopment plan zone",
        warnings=warnings,
    )

    # The plan must be normalized before the subdistrict because
    # subdistrict aliases use the canonical plan name in their key.
    redevelopment_plan = _normalize_plan_name(
        redevelopment_plan_raw,
        registry,
    )

    subdistrict = _normalize_subdistrict(
        raw_subdistrict=redevelopment_zone_raw,
        redevelopment_plan=redevelopment_plan,
        registry=registry,
    )

    # In some RDP polygons the official "base zoning" layer stores the plan
    # name in ZONE instead of an underlying Chapter 345 district.  Preserve
    # that raw attribute for audit, but do not misrepresent it as base zoning.
    base_zone_is_plan_label = bool(
        base_zone_raw
        and redevelopment_plan
        and _normalize_key(base_zone_raw)
        in {
            _normalize_key(redevelopment_plan),
            _normalize_key(
                re.sub(
                    r"\bredevelopment\s+plan\b",
                    "",
                    redevelopment_plan,
                    flags=re.IGNORECASE,
                )
            ),
        }
    )

    if redevelopment_records:
        source_names.append(
            "Jersey City Redevelopment Districts Layer"
        )

    # Base zoning and redevelopment status are independent spatial facts.  The
    # controlling plan can supersede a base district without erasing the
    # district returned by the official base-zoning layer.
    base_zone = None if base_zone_is_plan_label else base_zone_raw
    if base_zone_is_plan_label or (
        base_records and not base_zone_raw and base_replan_raw
    ):
        base_query_status = "not_separately_mapped"
    if (
        base_replan_raw
        and base_replan_raw.casefold() == "yes"
        and redevelopment_query_status == "not_detected"
    ):
        warnings.append(
            "Base zoning layer indicates REPLAN=Yes, but no redevelopment plan "
            "polygon was found. Manual review required."
        )
        redevelopment_query_status = "unresolved"

    # --------------------------------------------------
    # Historic District Layer
    # --------------------------------------------------

    historic_url = os.getenv("JC_HISTORIC_DISTRICT_LAYER_URL")
    historic_error: Exception | None = None
    try:
        historic_records = _query_optional_layer(
            env_name="JC_HISTORIC_DISTRICT_LAYER_URL",
            latitude=latitude,
            longitude=longitude,
            warnings=warnings,
        )
    except ZoningResolutionError as exc:
        historic_records = []
        historic_error = exc
        warnings.append(f"Historic-district query failed: {exc}")

    historic_district = _resolve_single_value(
        _unique_non_empty_values(
            historic_records,
            HISTORIC_DISTRICT_FIELD,
        ),
        label="historic district",
        warnings=warnings,
    )

    if historic_records:
        source_names.append(
            "Jersey City Historic Districts Layer"
        )

    # --------------------------------------------------
    # Overlay Layers
    # --------------------------------------------------

    overlay_zones: list[str] = []
    overlay_matches: list[SpatialFeatureMatch] = []
    overlay_errors: list[str] = []
    overlay_queried = False

    for overlay_config in OVERLAY_LAYER_CONFIGS:
        layer_url = os.getenv(overlay_config["env_name"])
        overlay_queried = overlay_queried or bool(layer_url)
        try:
            overlay_records = _query_optional_layer(
                env_name=overlay_config["env_name"],
                latitude=latitude,
                longitude=longitude,
                warnings=warnings,
            )
        except ZoningResolutionError as exc:
            overlay_records = []
            overlay_errors.append(str(exc))
            warnings.append(f"{overlay_config['name']} query failed: {exc}")

        if not overlay_records:
            continue

        overlay_name = overlay_config["name"]

        if overlay_name not in overlay_zones:
            overlay_zones.append(overlay_name)

        if overlay_name not in source_names:
            source_names.append(overlay_name)

        if len(overlay_records) > 1:
            warnings.append(
                f"{overlay_name} returned "
                f"{len(overlay_records)} features. "
                "Manual review may be required."
            )
        overlay_matches.extend(
            SpatialFeatureMatch(
                feature_id=str(
                    record.get("OBJECTID")
                    or record.get("FID")
                    or record.get("GLOBALID")
                    or f"{overlay_name}:{index}"
                ),
                name=overlay_name,
                raw_attributes=record,
            )
            for index, record in enumerate(overlay_records)
        )

    queried_at = datetime.now(timezone.utc)
    historic_result = SpatialRestrictionResult(
        restriction_type="historic",
        status=(
            SpatialQueryStatus.QUERY_FAILED
            if historic_error
            else SpatialQueryStatus.INTERSECTED
            if historic_records
            else SpatialQueryStatus.NOT_DETECTED
            if historic_url
            else SpatialQueryStatus.NOT_QUERIED
        ),
        query_succeeded=bool(historic_url) and historic_error is None,
        feature_count=len(historic_records),
        intersecting_features=[
            SpatialFeatureMatch(
                feature_id=str(
                    record.get("OBJECTID")
                    or record.get("FID")
                    or record.get("GLOBALID")
                    or index
                ),
                name=(
                    str(record.get(HISTORIC_DISTRICT_FIELD)).strip()
                    if record.get(HISTORIC_DISTRICT_FIELD) not in (None, "")
                    else None
                ),
                raw_attributes=record,
            )
            for index, record in enumerate(historic_records)
        ],
        source_layer="Jersey City Historic Districts Layer",
        source_layer_url_internal=historic_url,
        queried_at=queried_at,
        error_type=type(historic_error).__name__ if historic_error else None,
        error_message=str(historic_error) if historic_error else None,
    )
    overlay_result = SpatialRestrictionResult(
        restriction_type="overlay",
        status=(
            SpatialQueryStatus.QUERY_FAILED
            if overlay_errors
            else SpatialQueryStatus.INTERSECTED
            if overlay_matches
            else SpatialQueryStatus.NOT_DETECTED
            if overlay_queried
            else SpatialQueryStatus.NOT_QUERIED
        ),
        query_succeeded=overlay_queried and not overlay_errors,
        feature_count=len(overlay_matches),
        intersecting_features=overlay_matches,
        source_layer="Configured Jersey City Overlay Layers",
        queried_at=queried_at,
        error_type="ZoningResolutionError" if overlay_errors else None,
        error_message="; ".join(overlay_errors) or None,
    )

    return ZoningRecord(
        base_zone=base_zone,
        redevelopment_plan=redevelopment_plan,
        subdistrict=subdistrict,
        overlay_zones=overlay_zones,
        historic_district=historic_district,
        warnings=warnings,
        source_names=source_names,
        spatial_query_status={
            "base_zoning": base_query_status,
            "redevelopment_plan": redevelopment_query_status,
            "historic": historic_result.status.value,
            "overlay": overlay_result.status.value,
        },
        base_zoning_result=BaseZoningResult(
            zone_code=base_zone,
            query_status=base_query_status,
            source_layer="Jersey City Zoning Districts Layer",
            source_feature_ids=[
                str(
                    record.get("OBJECTID")
                    or record.get("FID")
                    or record.get("GLOBALID")
                    or index
                )
                for index, record in enumerate(base_records)
            ],
            raw_attributes=base_records,
            intersections=[
                ZoneIntersection(
                    zone_code=(
                        None
                        if base_zone_is_plan_label
                        else str(record.get(BASE_ZONE_FIELD)).strip()
                        if record.get(BASE_ZONE_FIELD) not in (None, "")
                        else None
                    ),
                    source_feature_id=str(
                        record.get("OBJECTID")
                        or record.get("FID")
                        or record.get("GLOBALID")
                        or index
                    ),
                )
                for index, record in enumerate(base_records)
            ],
            warning=next(
                (item for item in warnings if "base zoning" in item.casefold()),
                None,
            ),
        ),
        historic_result=historic_result,
        overlay_result=overlay_result,
    )
