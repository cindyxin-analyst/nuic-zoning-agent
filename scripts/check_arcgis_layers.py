from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import os
from dataclasses import dataclass

import requests
from dotenv import load_dotenv

from src.agent.orchestrator import resolve_property
load_dotenv()


@dataclass
class LayerCheck:
    name: str
    env_name: str
    expected_fields: list[str]


LAYERS = [
    LayerCheck(
        name="Base Zoning",
        env_name="JC_BASE_ZONING_LAYER_URL",
        expected_fields=[
            "ZONE",
            "REPLAN",
            "NAME",
            "LINK",
        ],
    ),
    LayerCheck(
        name="Redevelopment Plans",
        env_name="JC_REDEVELOPMENT_PLAN_LAYER_URL",
        expected_fields=[
            "RDP_NAME",
            "RDP_NUM",
            "LINK",
            "ZONES",
        ],
    ),
    LayerCheck(
        name="Historic Districts",
        env_name="JC_HISTORIC_DISTRICT_LAYER_URL",
        expected_fields=[
            "Name",
            "SYM",
            "LINK",
        ],
    ),
    LayerCheck(
        name="Restaurant Overlay Zone",
        env_name="JC_RESTAURANT_OVERLAY_LAYER_URL",
        expected_fields=[
            "FID",
            "LINK",
        ],
    ),
    LayerCheck(
        name="RiverView Arts District Overlay",
        env_name="JC_RIVERVIEW_ARTS_OVERLAY_LAYER_URL",
        expected_fields=[
            "FID",
            "LINK",
        ],
    ),
    LayerCheck(
        name="Palisade Preservation Overlay",
        env_name="JC_PALISADE_PRESERVATION_OVERLAY_LAYER_URL",
        expected_fields=[
            "FID",
            "LINK",
        ],
    ),
]

def check_address_against_all_layers(
    address: str,
) -> None:
    property_record = resolve_property(address)

    latitude = property_record.latitude
    longitude = property_record.longitude

    print("\n" + "#" * 80)
    print(f"ADDRESS SPATIAL TEST: {address}")
    print("#" * 80)

    print("Normalized Address:", property_record.normalized_address)
    print("Block:", property_record.block)
    print("Lot:", property_record.lot)
    print("Latitude:", latitude)
    print("Longitude:", longitude)

    layer_tests = [
        (
            "Base Zoning",
            "JC_BASE_ZONING_LAYER_URL",
        ),
        (
            "Redevelopment Plan",
            "JC_REDEVELOPMENT_PLAN_LAYER_URL",
        ),
        (
            "Historic District",
            "JC_HISTORIC_DISTRICT_LAYER_URL",
        ),
        (
            "Restaurant Overlay",
            "JC_RESTAURANT_OVERLAY_LAYER_URL",
        ),
        (
            "RiverView Arts Overlay",
            "JC_RIVERVIEW_ARTS_OVERLAY_LAYER_URL",
        ),
        (
            "Palisade Preservation Overlay",
            "JC_PALISADE_PRESERVATION_OVERLAY_LAYER_URL",
        ),
    ]

    for label, env_name in layer_tests:
        layer_url = os.getenv(env_name)

        if not layer_url:
            print(f"\nSKIPPED {label}: {env_name} is not configured.")
            continue

        check_spatial_query(
            layer_url=layer_url,
            latitude=latitude,
            longitude=longitude,
            label=f"{label} for {address}",
        )

def fetch_json(
    url: str,
    params: dict,
) -> dict:
    response = requests.get(
        url,
        params=params,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def check_metadata(
    layer: LayerCheck,
    layer_url: str,
) -> None:
    metadata = fetch_json(
        layer_url,
        params={
            "f": "json",
        },
    )

    print("\n" + "=" * 80)
    print(f"METADATA CHECK: {layer.name}")
    print("=" * 80)

    print("Layer URL:", layer_url)
    print("Layer Name:", metadata.get("name"))
    print("Geometry Type:", metadata.get("geometryType"))
    print("Object ID Field:", metadata.get("objectIdField"))

    fields = [
        field["name"]
        for field in metadata.get("fields", [])
    ]

    print("Fields:", fields)

    missing_fields = [
        field
        for field in layer.expected_fields
        if field not in fields
    ]

    if missing_fields:
        print("WARNING: Missing expected fields:", missing_fields)
    else:
        print("OK: Expected fields found.")


def check_simple_query(
    layer: LayerCheck,
    layer_url: str,
) -> None:
    query_url = f"{layer_url.rstrip('/')}/query"

    payload = fetch_json(
        query_url,
        params={
            "where": "1=1",
            "outFields": "*",
            "returnGeometry": "false",
            "resultRecordCount": 1,
            "f": "json",
        },
    )

    print("\n" + "-" * 80)
    print(f"SIMPLE QUERY CHECK: {layer.name}")
    print("-" * 80)

    if "error" in payload:
        print("ERROR:", payload["error"])
        return

    features = payload.get("features", [])

    print("Returned features:", len(features))

    if not features:
        print("WARNING: Query succeeded but returned 0 features.")
        return

    attributes = features[0].get("attributes", {})

    print("First feature attributes:")
    for key, value in attributes.items():
        print(f"  {key}: {value}")

def check_spatial_query(
    layer_url: str,
    latitude: float,
    longitude: float,
    label: str,
) -> None:
    query_url = f"{layer_url.rstrip('/')}/query"

    payload = fetch_json(
        query_url,
        params={
            "where": "1=1",
            "geometry": f"{longitude},{latitude}",
            "geometryType": "esriGeometryPoint",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "*",
            "returnGeometry": "false",
            "f": "json",
        },
    )

    print("\n" + "=" * 80)
    print(f"SPATIAL QUERY CHECK: {label}")
    print("=" * 80)

    if "error" in payload:
        print("ERROR:", payload["error"])
        return

    features = payload.get("features", [])

    print("Returned features:", len(features))

    if not features:
        print("WARNING: Spatial query returned 0 features.")
        return

    for index, feature in enumerate(features, start=1):
        attributes = feature.get("attributes", {})
        print(f"\nFeature {index} attributes:")
        for key, value in attributes.items():
            print(f"  {key}: {value}")

def main() -> None:
    for layer in LAYERS:
        layer_url = os.getenv(layer.env_name)

        if not layer_url:
            print("\n" + "=" * 80)
            print(f"SKIPPED: {layer.name}")
            print("=" * 80)
            print(f"{layer.env_name} is not configured.")
            continue

        check_metadata(
            layer=layer,
            layer_url=layer_url,
        )

        check_simple_query(
            layer=layer,
            layer_url=layer_url,
        )
        # Replace these with coordinates returned by Phase 3.
    # Example: run `python app.py`, enter an address,
    # then copy latitude and longitude here.
    latitude = 40.747083789086
    longitude = -74.05930002745902

    spatial_test_layers = [
        (
            "Base Zoning spatial test",
            "JC_BASE_ZONING_LAYER_URL",
        ),
        (
            "Redevelopment Plan spatial test",
            "JC_REDEVELOPMENT_PLAN_LAYER_URL",
        ),
        (
            "Historic District spatial test",
            "JC_HISTORIC_DISTRICT_LAYER_URL",
        ),
        (
            "Restaurant Overlay spatial test",
            "JC_RESTAURANT_OVERLAY_LAYER_URL",
        ),
        (
            "RiverView Arts Overlay spatial test",
            "JC_RIVERVIEW_ARTS_OVERLAY_LAYER_URL",
        ),
        (
            "Palisade Preservation Overlay spatial test",
            "JC_PALISADE_PRESERVATION_OVERLAY_LAYER_URL",
        ),
    ]

    for label, env_name in spatial_test_layers:
        layer_url = os.getenv(env_name)

        if not layer_url:
            print(f"\nSKIPPED: {label}")
            print(f"{env_name} is not configured.")
            continue

        check_spatial_query(
            layer_url=layer_url,
            latitude=latitude,
            longitude=longitude,
            label=label,
        )
        test_addresses = [
        "285 Liberty Ave, Jersey City, NJ",
        "127-129 Warner Ave, Jersey City, NJ",
        "2859 Kennedy Blvd, Jersey City, NJ",
    ]

    for address in test_addresses:
        check_address_against_all_layers(address)


if __name__ == "__main__":
    main()

def check_spatial_query(
    layer_url: str,
    latitude: float,
    longitude: float,
    label: str,
) -> None:
    query_url = f"{layer_url.rstrip('/')}/query"

    payload = fetch_json(
        query_url,
        params={
            "where": "1=1",
            "geometry": f"{longitude},{latitude}",
            "geometryType": "esriGeometryPoint",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": "*",
            "returnGeometry": "false",
            "f": "json",
        },
    )

    print("\n" + "=" * 80)
    print(f"SPATIAL QUERY CHECK: {label}")
    print("=" * 80)

    if "error" in payload:
        print("ERROR:", payload["error"])
        return

    features = payload.get("features", [])

    print("Returned features:", len(features))

    for feature in features:
        attributes = feature.get("attributes", {})
        print(attributes)