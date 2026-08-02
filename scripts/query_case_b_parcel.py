"""Query Jersey City Parcel API for Case B."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import requests

PARCEL_URL = (
    "https://data.jerseycitynj.gov/"
    "api/explore/v2.1/catalog/datasets/"
    "jersey-city-parcels/records"
)

BLOCK = "27001"
LOT = "9"

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = (
    PROJECT_ROOT
    / "validation"
    / "case_B_jackson_hill_zone_1"
    / "evidence"
    / "parcel_api_response.json"
)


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
    where_clause = f'block = "{BLOCK}" AND lot = "{LOT}"'
    params = {"where": where_clause, "limit": 10}

    print("=" * 72)
    print("Case B — Jersey City Parcel API Query")
    print("=" * 72)
    print("\nCase:")
    print("127-129 Warner Ave, Jersey City, NJ")
    print("\nExpected Phase 1 parcel:")
    print(f"Block: {BLOCK}")
    print(f"Lot:   {LOT}")
    print("\nWhere clause:")
    print(where_clause)

    try:
        response = requests.get(PARCEL_URL, params=params, timeout=30)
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
        print("\nNo parcel records returned.")
        print(f"Raw response saved to: {OUTPUT_PATH}")
        return 2

    if len(results) > 1:
        print(
            "\nWARNING: Multiple parcel records returned. "
            "Do not automatically select the first record."
        )

    for index, record in enumerate(results, start=1):
        if not isinstance(record, dict):
            continue

        container_type, geometry_type = get_geometry_types(record)
        point = record.get("geo_point_2d")

        print("\n" + "-" * 72)
        print(f"Result {index}")
        print("-" * 72)
        print(f"Address Number:      {record.get('hnum')}")
        print(f"Street Name:         {record.get('hadd')}")
        print(f"Block:               {record.get('block')}")
        print(f"Lot:                 {record.get('lot')}")
        print(f"Qualifier:           {record.get('qual')}")
        print(f"X_UID:               {record.get('x_uid')}")
        print(f"PAMS_PIN:            {record.get('pams_pin')}")
        print(f"Unique ID:           {record.get('uniqueid')}")
        print(f"CACRES:              {record.get('cacres')}")
        print(f"Shape Area:          {record.get('shape_area')}")
        print(f"Shape Length:        {record.get('shape_leng')}")
        print(f"Geometry Container:  {container_type}")
        print(f"Actual Geometry:     {geometry_type}")

        if isinstance(point, dict):
            print(f"Representative Lon:  {point.get('lon')}")
            print(f"Representative Lat:  {point.get('lat')}")
        else:
            print("Representative Point: Not available")

    print("\n" + "=" * 72)
    print("VALIDATION SUMMARY")
    print("=" * 72)
    print(f"\nExpected Block: {BLOCK}")
    print(f"Expected Lot:   {LOT}")
    print(f"Records:        {len(results)}")

    if len(results) == 1 and isinstance(results[0], dict):
        record = results[0]
        print(f"Returned Block: {record.get('block')}")
        print(f"Returned Lot:   {record.get('lot')}")
        print(
            "Candidate Match:",
            "MATCH"
            if record.get("block") == BLOCK and record.get("lot") == LOT
            else "CONFLICT",
        )

    print(f"\nRaw response saved to: {OUTPUT_PATH}")

    if len(results) != 1:
        print(
            "\nNext step: inspect all returned parcel records before "
            "running the zoning query."
        )
        return 3

    print(
        "\nNext step: run query_case_b_zoning.py. "
        "It will read the representative point from this saved response."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
