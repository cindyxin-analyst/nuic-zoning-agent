"""Query Jersey City Zoning API for Case B using saved parcel point."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import requests

ZONING_URL = (
    "https://data.jerseycitynj.gov/"
    "api/explore/v2.1/catalog/datasets/"
    "zoning-map-20181/records"
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

PARCEL_RESPONSE_PATH = (
    PROJECT_ROOT
    / "validation"
    / "case_B_jackson_hill_zone_1"
    / "evidence"
    / "parcel_api_response.json"
)

OUTPUT_PATH = (
    PROJECT_ROOT
    / "validation"
    / "case_B_jackson_hill_zone_1"
    / "evidence"
    / "zoning_api_response.json"
)


def load_case_b_point() -> tuple[float, float]:
    if not PARCEL_RESPONSE_PATH.exists():
        raise FileNotFoundError(
            "Parcel response not found. Run query_case_b_parcel.py first."
        )

    data = json.loads(PARCEL_RESPONSE_PATH.read_text(encoding="utf-8"))
    results = data.get("results")

    if not isinstance(results, list) or len(results) != 1:
        raise ValueError(
            "Expected exactly one validated parcel record before zoning lookup."
        )

    record = results[0]
    if not isinstance(record, dict):
        raise ValueError("Parcel result is not a JSON object.")

    point = record.get("geo_point_2d")
    if not isinstance(point, dict):
        raise ValueError("Parcel record has no usable geo_point_2d.")

    lon = point.get("lon")
    lat = point.get("lat")

    if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
        raise ValueError("Longitude or latitude is missing or invalid.")

    return float(lon), float(lat)


def get_geometry_types(record: dict[str, Any]) -> tuple[str, str]:
    geo_shape = record.get("geo_shape")
    if not isinstance(geo_shape, dict):
        return "Not available", "Not available"

    container_type = str(geo_shape.get("type", "Not available"))
    geometry = geo_shape.get("geometry")

    if not isinstance(geometry, dict):
        return container_type, "Not available"

    return container_type, str(geometry.get("type", "Not available"))


def save_response(data: dict[str, Any]) -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def main() -> int:
    try:
        lon, lat = load_case_b_point()
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}")
        return 1

    where_clause = (
        "intersects("
        "geo_shape, "
        f"geom'POINT({lon} {lat})'"
        ")"
    )

    params = {"where": where_clause, "limit": 10}

    print("=" * 72)
    print("Case B — Jersey City Zoning API Query")
    print("=" * 72)
    print("\nCase:")
    print("127-129 Warner Ave, Jersey City, NJ")
    print("\nInput point from Case B parcel API response:")
    print(f"Longitude: {lon}")
    print(f"Latitude:  {lat}")
    print("\nWhere clause:")
    print(where_clause)

    try:
        response = requests.get(ZONING_URL, params=params, timeout=30)
        print("\nRequest URL:")
        print(response.url)
        print(f"\nHTTP status: {response.status_code}")
        response.raise_for_status()
    except requests.Timeout:
        print("\nERROR: Request timed out after 30 seconds.")
        return 1
    except requests.ConnectionError as exc:
        print("\nERROR: Connection failed.")
        print(exc)
        return 1
    except requests.HTTPError as exc:
        print("\nERROR: HTTP request failed.")
        print(exc)
        print("\nResponse body:")
        print(response.text)
        return 1
    except requests.RequestException as exc:
        print("\nERROR: Unexpected request error.")
        print(exc)
        return 1

    try:
        data = response.json()
    except ValueError as exc:
        print("\nERROR: Response is not valid JSON.")
        print(exc)
        return 1

    if not isinstance(data, dict):
        print("\nERROR: Top-level response is not a JSON object.")
        return 1

    results = data.get("results")
    total_count = data.get("total_count")

    print("\n" + "=" * 72)
    print("API RESULT")
    print("=" * 72)
    print(f"\nTotal records returned: {total_count}")

    if not isinstance(results, list):
        print("\nERROR: Missing or invalid results list.")
        return 1

    save_response(data)

    if not results:
        print("\nNo zoning records returned for the parcel point.")
        print(f"Raw response saved to: {OUTPUT_PATH}")
        return 2

    if len(results) > 1:
        print(
            "\nWARNING: Multiple zoning records returned. "
            "Preserve all results and investigate boundary/overlap conditions."
        )

    for index, record in enumerate(results, start=1):
        if not isinstance(record, dict):
            continue

        container_type, geometry_type = get_geometry_types(record)

        print("\n" + "-" * 72)
        print(f"Result {index}")
        print("-" * 72)
        print(f"Zone:               {record.get('zone')}")
        print(f"Replan:             {record.get('replan')}")
        print(f"Name:               {record.get('name')}")
        print(f"Adoption Date:      {record.get('adpt_date')}")
        print(f"Symbol:             {record.get('symbol')}")
        print(f"Number:             {record.get('number')}")
        print(f"Key:                {record.get('key')}")
        print(f"Acre:               {record.get('acre')}")
        print(f"Square Feet:        {record.get('sq_feet')}")
        print(f"Geometry Container: {container_type}")
        print(f"Actual Geometry:    {geometry_type}")

    print("\n" + "=" * 72)
    print("VALIDATION SUMMARY")
    print("=" * 72)
    print(f"\nRecords returned: {len(results)}")

    for index, record in enumerate(results, start=1):
        if isinstance(record, dict):
            print(
                f"Result {index}: "
                f"zone={record.get('zone')}, "
                f"replan={record.get('replan')}, "
                f"name={record.get('name')}"
            )

    print(f"\nRaw response saved to: {OUTPUT_PATH}")
    print(
        "\nNext step: compare these API candidate values with:\n"
        "1. Interactive Zoning Map redevelopment-plan layer;\n"
        "2. redevelopment district layer;\n"
        "3. Jackson Hill plan boundary and land-use map;\n"
        "4. current amended plan document."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
