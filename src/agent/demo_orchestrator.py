from __future__ import annotations

import os
import re
from typing import Any

import requests


GEOCODER_URL = (
    "https://geocode.arcgis.com/arcgis/rest/services/"
    "World/GeocodeServer/findAddressCandidates"
)
REQUEST_TIMEOUT_SECONDS = 20
ARCGIS_TIMEOUT_SECONDS = float(os.getenv("NUIC_ARCGIS_TIMEOUT_SECONDS", "30"))
ARCGIS_MAX_ATTEMPTS = max(1, min(2, int(os.getenv("NUIC_ARCGIS_MAX_ATTEMPTS", "2"))))
MINIMUM_GEOCODING_SCORE = 90.0

LAYER_CONFIGS = (
    {
        "key": "base_zoning",
        "name": "Base Zoning",
        "url": "https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Zoning_Districts/FeatureServer/0",
        "out_fields": "ZONE,REPLAN,NAME,LINK",
    },
    {
        "key": "redevelopment_plan",
        "name": "Redevelopment Plan",
        "url": "https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Redevelopment_Districts/FeatureServer/0",
        "out_fields": "RDP_NAME,ZONES,LINK",
    },
    {
        "key": "historic_district",
        "name": "Historic District",
        "url": "https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Historic_Districts/FeatureServer/1",
        "out_fields": "Name",
    },
    {
        "key": "restaurant_overlay",
        "name": "Restaurant Overlay",
        "url": "https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Interactive_Zoning_Map/FeatureServer/2",
        "out_fields": "*",
    },
    {
        "key": "riverview_arts_overlay",
        "name": "RiverView Arts District Overlay",
        "url": "https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Interactive_Zoning_Map/FeatureServer/3",
        "out_fields": "*",
    },
    {
        "key": "palisade_preservation_overlay",
        "name": "Palisade Preservation Overlay",
        "url": "https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Interactive_Zoning_Map/FeatureServer/4",
        "out_fields": "*",
    },
)


class DemoLookupError(RuntimeError):
    """Raised when the demo cannot obtain a reliable address match."""


def normalize_jersey_city_address(address: str) -> str:
    """Clean an address and append Jersey City context when it is absent."""
    cleaned = re.sub(r"\s+", " ", address).strip(" ,")
    if not cleaned:
        raise ValueError("Property address cannot be empty.")
    lowered = cleaned.casefold()
    if "jersey city" not in lowered:
        return f"{cleaned}, Jersey City, NJ"
    if " nj" not in lowered and "new jersey" not in lowered:
        return f"{cleaned}, NJ"
    return cleaned


def geocode_jersey_city_address(
    address: str,
    *,
    session: Any = requests,
) -> dict[str, Any]:
    """Resolve an address through the public ArcGIS World Geocoder."""
    query_address = normalize_jersey_city_address(address)
    params = {
        "SingleLine": query_address,
        "sourceCountry": "USA",
        "searchExtent": "-74.15,40.65,-74.00,40.80",
        "locationType": "rooftop",
        "maxLocations": 1,
        "outFields": "Addr_type,City,Region",
        "forStorage": "false",
        "f": "json",
    }
    try:
        response = session.get(
            GEOCODER_URL,
            params=params,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise DemoLookupError(
            "The public address service is unavailable right now. Please try again."
        ) from exc
    if not isinstance(payload, dict) or payload.get("error"):
        raise DemoLookupError("The address service returned an invalid response.")
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise DemoLookupError(
            "No address match was found. Check the street number and name, then try again."
        )
    candidate = candidates[0]
    try:
        score = float(candidate["score"])
        location = candidate["location"]
        latitude = float(location["y"])
        longitude = float(location["x"])
        matched_address = str(candidate["address"])
    except (KeyError, TypeError, ValueError) as exc:
        raise DemoLookupError("The address match did not include valid coordinates.") from exc
    if score < MINIMUM_GEOCODING_SCORE:
        raise DemoLookupError(
            f"The best address match was below the confidence threshold ({score:.1f}/100). "
            "Please enter a more complete Jersey City address."
        )
    return {
        "input_address": address.strip(),
        "query_address": query_address,
        "matched_address": matched_address,
        "score": score,
        "latitude": latitude,
        "longitude": longitude,
    }


def query_arcgis_point_layer(
    layer: dict[str, str],
    *,
    latitude: float,
    longitude: float,
    session: Any = requests,
    timeout_seconds: float | None = None,
) -> list[dict[str, Any]]:
    """Return point-intersecting attributes from one public ArcGIS layer."""
    params = {
        "f": "json",
        "where": "1=1",
        "geometry": f"{longitude},{latitude}",
        "geometryType": "esriGeometryPoint",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": layer["out_fields"],
        "returnGeometry": "false",
    }
    last_timeout: requests.Timeout | None = None
    for attempt in range(ARCGIS_MAX_ATTEMPTS):
        try:
            response = session.get(
                f"{layer['url'].rstrip('/')}/query",
                params=params,
                timeout=timeout_seconds or ARCGIS_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            payload = response.json()
            break
        except requests.Timeout as exc:
            last_timeout = exc
            if attempt + 1 == ARCGIS_MAX_ATTEMPTS:
                raise DemoLookupError(
                    f"{layer['name']} timed out after {ARCGIS_MAX_ATTEMPTS} attempts."
                ) from exc
    else:  # pragma: no cover - loop always returns or raises
        raise DemoLookupError(f"{layer['name']} timed out.") from last_timeout
    if not isinstance(payload, dict) or payload.get("error"):
        raise DemoLookupError(f"{layer['name']} returned an invalid GIS response.")
    features = payload.get("features", [])
    if not isinstance(features, list):
        raise DemoLookupError(f"{layer['name']} returned invalid feature data.")
    return [
        feature["attributes"]
        for feature in features
        if isinstance(feature, dict) and isinstance(feature.get("attributes"), dict)
    ]


def _first_value(records: list[dict[str, Any]], field: str) -> Any:
    for record in records:
        value = record.get(field)
        if value not in (None, ""):
            return value
    return None


def retrieve_live_zoning_context(
    address: str,
    *,
    session: Any = requests,
) -> dict[str, Any]:
    """Geocode an address and independently query all six public GIS layers."""
    location = geocode_jersey_city_address(address, session=session)
    matches: dict[str, list[dict[str, Any]]] = {}
    layer_rows: list[dict[str, Any]] = []
    warnings: list[str] = []
    spatial_query_status: dict[str, str] = {}
    for layer in LAYER_CONFIGS:
        try:
            records = query_arcgis_point_layer(
                layer,
                latitude=location["latitude"],
                longitude=location["longitude"],
                session=session,
            )
            matches[layer["key"]] = records
            spatial_query_status[layer["key"]] = "resolved"
            layer_rows.append(
                {
                    "Layer": layer["name"],
                    "Matched": bool(records),
                    "Attributes": records,
                }
            )
        except (requests.RequestException, ValueError, DemoLookupError) as exc:
            matches[layer["key"]] = []
            spatial_query_status[layer["key"]] = "query_failed"
            warnings.append(f"{layer['name']} could not be checked: {exc}")
            layer_rows.append(
                {
                    "Layer": layer["name"],
                    "Matched": "Unavailable",
                    "Attributes": {"error": str(exc)},
                }
            )

    base_records = matches["base_zoning"]
    redevelopment_records = matches["redevelopment_plan"]
    historic_records = matches["historic_district"]
    overlays = [
        layer["name"]
        for layer in LAYER_CONFIGS[3:]
        if matches[layer["key"]]
    ]
    return {
        "location": location,
        "base_zoning": {
            "zone": _first_value(base_records, "ZONE"),
            "replan": _first_value(base_records, "REPLAN"),
            "name": _first_value(base_records, "NAME"),
            "link": _first_value(base_records, "LINK"),
        },
        "redevelopment_plan": {
            "plan": _first_value(redevelopment_records, "RDP_NAME"),
            "internal_zone": _first_value(redevelopment_records, "ZONES"),
            "link": _first_value(redevelopment_records, "LINK"),
        },
        "historic_district": _first_value(historic_records, "Name"),
        "overlays": overlays,
        "layer_matches": layer_rows,
        "warnings": warnings,
        "spatial_query_status": spatial_query_status,
    }


def analyze_property_for_demo(
    *,
    address: str,
    zoning_context: dict[str, Any],
) -> dict[str, Any] | None:
    """Safely invoke Phase 6-10 only when explicitly enabled for the demo."""
    if os.getenv("NUIC_DEMO_ENABLE_DEEP_ANALYSIS") != "1":
        return None
    if not (
        zoning_context.get("redevelopment_plan", {}).get("plan")
        or zoning_context.get("base_zoning", {}).get("zone")
    ):
        return None
    try:
        from src.agent.orchestrator import run_feasibility_analysis
        from src.agent.schemas import AgentRunRequest, AgentRunStatus

        result = run_feasibility_analysis(AgentRunRequest(address=address))
        if result.status is AgentRunStatus.FAILED or result.report_payload is None:
            return None
        return result.model_dump(mode="json")
    except Exception:
        return None
