"""Query the Jersey City Parcel API for Case C.

Case:
2859 Kennedy Blvd, Jersey City, NJ
Block 10601 / Lot 48

Purpose:
- Query the parcel dataset by Block and Lot.
- Print the matching parcel record(s).
- Validate address, Block, Lot, qualifier, geometry, and representative point.
- Save the raw API response as Phase 2 evidence.

This is a Phase 2 validation script, not a production parcel-resolution pipeline.
"""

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

BLOCK = "10601"
LOT = "48"

PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_PATH = (
    PROJECT_ROOT
    / "validation"
    / "case_C_complex"
    / "evidence"
    / "parcel_api_response.json"
)


def get_geometry_types(record: dict[str, Any]) -> tuple[str, str]:
    """Return the outer geo_shape type and inner geometry type."""

    geo_shape = record.get("geo_shape")

    if not isinstance(geo_shape, dict):
        return "Not available", "Not available"

    container_type = str(
        geo_shape.get("type", "Not available")
    )

    geometry = geo_shape.get("geometry")

    if not isinstance(geometry, dict):
        return container_type, "Not available"

    geometry_type = str(
        geometry.get("type", "Not available")
    )

    return container_type, geometry_type


def save_response(data: dict[str, Any]) -> None:
    """Save the raw API response to the Case C evidence folder."""

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def main() -> int:
    """Run the Case C parcel API query."""

    where_clause = (
        f'block = "{BLOCK}" '
        f'AND lot = "{LOT}"'
    )

    params = {
        "where": where_clause,
        "limit": 10,
    }

    print("=" * 72)
    print("Case C — Jersey City Parcel API Query")
    print("=" * 72)

    print()
    print("Case:")
    print("2859 Kennedy Blvd, Jersey City, NJ")

    print()
    print("Expected Phase 1 parcel:")
    print(f"Block: {BLOCK}")
    print(f"Lot:   {LOT}")

    print()
    print("Where clause:")
    print(where_clause)

    try:
        response = requests.get(
            PARCEL_URL,
            params=params,
            timeout=30,
        )

        print()
        print("Request URL:")
        print(response.url)

        print()
        print(f"HTTP status: {response.status_code}")

        response.raise_for_status()

    except requests.Timeout:
        print()
        print("ERROR: Request timed out after 30 seconds.")
        return 1

    except requests.ConnectionError as exc:
        print()
        print("ERROR: Connection failed.")
        print(exc)
        return 1

    except requests.HTTPError as exc:
        print()
        print("ERROR: HTTP request failed.")
        print(exc)

        print()
        print("Response body:")
        print(response.text)

        return 1

    except requests.RequestException as exc:
        print()
        print("ERROR: Unexpected request error.")
        print(exc)
        return 1

    try:
        data = response.json()

    except ValueError as exc:
        print()
        print("ERROR: Response is not valid JSON.")
        print(exc)
        return 1

    if not isinstance(data, dict):
        print()
        print("ERROR: Top-level response is not a JSON object.")
        return 1

    results = data.get("results")
    total_count = data.get("total_count")

    print()
    print("=" * 72)
    print("API RESULT")
    print("=" * 72)

    print()
    print(f"Total records returned: {total_count}")

    if not isinstance(results, list):
        print()
        print("ERROR: Missing or invalid results list.")
        return 1

    save_response(data)

    if not results:
        print()
        print("No parcel records returned.")
        print(f"Raw response saved to: {OUTPUT_PATH}")
        return 2

    if len(results) > 1:
        print()
        print(
            "WARNING: Multiple parcel records returned. "
            "Do not automatically select the first record."
        )

    for index, record in enumerate(
        results,
        start=1,
    ):
        if not isinstance(record, dict):
            continue

        container_type, geometry_type = (
            get_geometry_types(record)
        )

        point = record.get("geo_point_2d")

        print()
        print("-" * 72)
        print(f"Result {index}")
        print("-" * 72)

        print(
            f"Address Number:      "
            f"{record.get('hnum')}"
        )

        print(
            f"Street Name:         "
            f"{record.get('hadd')}"
        )

        print(
            f"Block:               "
            f"{record.get('block')}"
        )

        print(
            f"Lot:                 "
            f"{record.get('lot')}"
        )

        print(
            f"Qualifier:           "
            f"{record.get('qual')}"
        )

        print(
            f"X_UID:               "
            f"{record.get('x_uid')}"
        )

        print(
            f"PAMS_PIN:            "
            f"{record.get('pams_pin')}"
        )

        print(
            f"Unique ID:           "
            f"{record.get('uniqueid')}"
        )

        print(
            f"CACRES:              "
            f"{record.get('cacres')}"
        )

        print(
            f"Shape Area:          "
            f"{record.get('shape_area')}"
        )

        print(
            f"Shape Length:        "
            f"{record.get('shape_leng')}"
        )

        print(
            f"Geometry Container:  "
            f"{container_type}"
        )

        print(
            f"Actual Geometry:     "
            f"{geometry_type}"
        )

        if isinstance(point, dict):
            print(
                f"Representative Lon:  "
                f"{point.get('lon')}"
            )

            print(
                f"Representative Lat:  "
                f"{point.get('lat')}"
            )

        else:
            print(
                "Representative Point: "
                "Not available"
            )

    print()
    print("=" * 72)
    print("VALIDATION SUMMARY")
    print("=" * 72)

    print()
    print(f"Expected Block: {BLOCK}")
    print(f"Expected Lot:   {LOT}")
    print(f"Records:        {len(results)}")

    if (
        len(results) == 1
        and isinstance(results[0], dict)
    ):
        record = results[0]

        print(
            f"Returned Block: "
            f"{record.get('block')}"
        )

        print(
            f"Returned Lot:   "
            f"{record.get('lot')}"
        )

        candidate_match = (
            "MATCH"
            if (
                record.get("block") == BLOCK
                and record.get("lot") == LOT
            )
            else "CONFLICT"
        )

        print(
            f"Candidate Match: "
            f"{candidate_match}"
        )

    print()
    print(
        f"Raw response saved to: "
        f"{OUTPUT_PATH}"
    )

    if len(results) != 1:
        print()
        print(
            "Next step: inspect all returned parcel records "
            "before running the zoning query."
        )
        return 3

    print()
    print(
        "Next step: run query_case_c_zoning.py. "
        "It will read the representative point "
        "from this saved parcel response."
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
