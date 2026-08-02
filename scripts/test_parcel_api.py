"""Smoke test for the Jersey City Parcels API.

Purpose:
- Confirm the API is reachable.
- Confirm the response is JSON.
- Print total_count.
- Print the first record's field names.
- Detect and print the first record's geometry type.
- Save the one-record API response to data/samples/parcel_sample.json.

This script is intentionally a smoke test, not a production parcel lookup pipeline.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import requests


BASE_URL = (
    "https://data.jerseycitynj.gov/"
    "api/explore/v2.1/catalog/datasets/"
    "jersey-city-parcels/records"
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_PATH = PROJECT_ROOT / "data" / "samples" / "parcel_sample.json"


def detect_geometry_type(record: dict[str, Any]) -> str:
    """Return a readable geometry type from common GeoJSON-like fields."""

    preferred_keys = (
        "geo_shape",
        "geometry",
        "geom",
        "the_geom",
    )

    for key in preferred_keys:
        value = record.get(key)

        if isinstance(value, dict):
            geometry_type = value.get("type")

            if geometry_type:
                return str(geometry_type)

        if isinstance(value, str):
            try:
                parsed = json.loads(value)

            except json.JSONDecodeError:
                continue

            if isinstance(parsed, dict) and parsed.get("type"):
                return str(parsed["type"])

    geojson_types = {
        "Point",
        "MultiPoint",
        "LineString",
        "MultiLineString",
        "Polygon",
        "MultiPolygon",
        "GeometryCollection",
    }

    for value in record.values():

        if isinstance(value, dict):
            candidate = value.get("type")

            if candidate in geojson_types:
                return str(candidate)

    return "Not detected"


def save_sample(data: dict[str, Any]) -> None:
    """Save the smoke-test response for later schema inspection."""

    SAMPLE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    SAMPLE_PATH.write_text(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def main() -> int:
    """Run the parcel API smoke test."""

    params = {
        "limit": 1,
    }

    print("=" * 70)
    print("Jersey City Parcel API Smoke Test")
    print("=" * 70)

    print(f"Endpoint: {BASE_URL}")
    print(f"Params: {params}")
    print()

    try:
        response = requests.get(
            BASE_URL,
            params=params,
            timeout=30,
        )

        print(
            f"HTTP status: "
            f"{response.status_code}"
        )

        print(
            f"Content-Type: "
            f"{response.headers.get('Content-Type', 'Unknown')}"
        )

        response.raise_for_status()

    except requests.Timeout:

        print("API reachable: No")

        print(
            "Unexpected issue: "
            "Request timed out after 30 seconds."
        )

        return 1

    except requests.ConnectionError as exc:

        print("API reachable: No")

        print(
            f"Unexpected issue: "
            f"Connection error: {exc}"
        )

        return 1

    except requests.HTTPError as exc:

        print(
            "API reachable: Yes, "
            "but HTTP request failed."
        )

        print(
            f"Unexpected issue: {exc}"
        )

        return 1

    except requests.RequestException as exc:

        print("API reachable: Unknown")

        print(
            f"Unexpected issue: {exc}"
        )

        return 1

    try:
        data = response.json()

    except ValueError as exc:

        print("API reachable: Yes")
        print("Response: Not valid JSON")

        print(
            f"Unexpected issue: {exc}"
        )

        return 1

    print("API reachable: Yes")
    print("Response: JSON")

    if not isinstance(data, dict):

        print(
            "Unexpected issue: "
            f"Top-level JSON is "
            f"{type(data).__name__}, "
            "not object/dict."
        )

        return 1

    total_count = data.get("total_count")
    results = data.get("results")

    print(
        f"Total count: {total_count}"
    )

    if not isinstance(results, list):

        print(
            "Unexpected issue: "
            "'results' is missing "
            "or is not a list."
        )

        return 1

    if not results:

        print(
            "Unexpected issue: "
            "API returned an empty results list."
        )

        save_sample(data)

        print(
            f"Sample saved to: {SAMPLE_PATH}"
        )

        return 1

    first_record = results[0]

    if not isinstance(first_record, dict):

        print(
            "Unexpected issue: "
            "First result is not a JSON object."
        )

        return 1

    field_names = sorted(
        first_record.keys()
    )

    geometry_type = detect_geometry_type(
        first_record
    )

    print()
    print("Field names:")

    for field_name in field_names:
        print(
            f"  - {field_name}"
        )

    print()

    print(
        f"Geometry type: "
        f"{geometry_type}"
    )

    print()
    print("First result:")

    print(
        json.dumps(
            first_record,
            indent=2,
            ensure_ascii=False,
        )
    )

    save_sample(data)

    print()

    print(
        f"Sample saved to: "
        f"{SAMPLE_PATH}"
    )

    print(
        "Unexpected issues: "
        "None detected by the smoke test."
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())