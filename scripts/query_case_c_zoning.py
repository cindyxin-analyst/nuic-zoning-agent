"""Query the Jersey City Zoning API for Case C.

Case:
2859 Kennedy Blvd, Jersey City, NJ

Purpose:
- Read the validated Case C parcel API response.
- Extract the parcel representative point.
- Query the zoning dataset using an ODSQL intersects() filter.
- Print all zoning records returned.
- Save the raw zoning API response as Phase 2 evidence.

Important:
This query can validate a zoning or redevelopment-plan candidate.
It does not independently prove the internal Journal Square 2060 district
(Zone 3 - Commercial Center). Internal zone resolution must still be
cross-checked against the redevelopment district layer and governing plan.
"""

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
    / "case_C_complex"
    / "evidence"
    / "parcel_api_response.json"
)

OUTPUT_PATH = (
    PROJECT_ROOT
    / "validation"
    / "case_C_complex"
    / "evidence"
    / "zoning_api_response.json"
)


def load_case_c_point() -> tuple[float, float]:
    """Load representative lon/lat from the saved Case C parcel response."""

    if not PARCEL_RESPONSE_PATH.exists():
        raise FileNotFoundError(
            "Parcel response not found. "
            "Run query_case_c_parcel.py first."
        )

    data = json.loads(
        PARCEL_RESPONSE_PATH.read_text(
            encoding="utf-8"
        )
    )

    results = data.get("results")

    if (
        not isinstance(results, list)
        or len(results) != 1
    ):
        raise ValueError(
            "Expected exactly one validated parcel record "
            "before zoning lookup."
        )

    record = results[0]

    if not isinstance(record, dict):
        raise ValueError(
            "Parcel result is not a JSON object."
        )

    point = record.get("geo_point_2d")

    if not isinstance(point, dict):
        raise ValueError(
            "Parcel record has no usable geo_point_2d."
        )

    lon = point.get("lon")
    lat = point.get("lat")

    if not isinstance(
        lon,
        (int, float),
    ):
        raise ValueError(
            "Longitude is missing or invalid."
        )

    if not isinstance(
        lat,
        (int, float),
    ):
        raise ValueError(
            "Latitude is missing or invalid."
        )

    return float(lon), float(lat)


def get_geometry_types(
    record: dict[str, Any],
) -> tuple[str, str]:
    """Return outer geo_shape type and inner geometry type."""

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
    """Save raw zoning API response to Case C evidence."""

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
    """Run the Case C zoning API query."""

    try:
        lon, lat = load_case_c_point()

    except (
        FileNotFoundError,
        ValueError,
        json.JSONDecodeError,
    ) as exc:
        print(f"ERROR: {exc}")
        return 1

    where_clause = (
        "intersects("
        "geo_shape, "
        f"geom'POINT({lon} {lat})'"
        ")"
    )

    params = {
        "where": where_clause,
        "limit": 10,
    }

    print("=" * 72)
    print("Case C — Jersey City Zoning API Query")
    print("=" * 72)

    print()
    print("Case:")
    print("2859 Kennedy Blvd, Jersey City, NJ")

    print()
    print(
        "Input point from Case C "
        "parcel API response:"
    )

    print(f"Longitude: {lon}")
    print(f"Latitude:  {lat}")

    print()
    print("Where clause:")
    print(where_clause)

    try:
        response = requests.get(
            ZONING_URL,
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
        print(
            "No zoning records returned "
            "for the parcel point."
        )

        print(
            f"Raw response saved to: "
            f"{OUTPUT_PATH}"
        )

        return 2

    if len(results) > 1:
        print()
        print(
            "WARNING: Multiple zoning records returned. "
            "Preserve all results and investigate "
            "boundary or overlapping polygon conditions."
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

        print()
        print("-" * 72)
        print(f"Result {index}")
        print("-" * 72)

        print(
            f"Zone:               "
            f"{record.get('zone')}"
        )

        print(
            f"Replan:             "
            f"{record.get('replan')}"
        )

        print(
            f"Name:               "
            f"{record.get('name')}"
        )

        print(
            f"Adoption Date:      "
            f"{record.get('adpt_date')}"
        )

        print(
            f"Symbol:             "
            f"{record.get('symbol')}"
        )

        print(
            f"Number:             "
            f"{record.get('number')}"
        )

        print(
            f"Key:                "
            f"{record.get('key')}"
        )

        print(
            f"Acre:               "
            f"{record.get('acre')}"
        )

        print(
            f"Square Feet:        "
            f"{record.get('sq_feet')}"
        )

        print(
            f"Geometry Container: "
            f"{container_type}"
        )

        print(
            f"Actual Geometry:    "
            f"{geometry_type}"
        )

    print()
    print("=" * 72)
    print("VALIDATION SUMMARY")
    print("=" * 72)

    print()
    print(f"Records returned: {len(results)}")

    for index, record in enumerate(
        results,
        start=1,
    ):
        if isinstance(record, dict):
            print(
                f"Result {index}: "
                f"zone={record.get('zone')}, "
                f"replan={record.get('replan')}, "
                f"name={record.get('name')}"
            )

    print()
    print(
        f"Raw response saved to: "
        f"{OUTPUT_PATH}"
    )

    print()
    print(
        "Interpretation rule:"
    )

    print(
        "A redevelopment-plan result from this API "
        "does not independently prove:"
    )

    print(
        "Journal Square 2060 "
        "→ Zone 3 - Commercial Center "
        "→ Section X.C"
    )

    print()
    print(
        "Next step: compare the API candidate result with:"
    )

    print(
        "1. Interactive Zoning Map redevelopment-plan layer;"
    )

    print(
        "2. redevelopment district layer;"
    )

    print(
        "3. Journal Square 2060 Zone Districts Map;"
    )

    print(
        "4. current amended plan document;"
    )

    print(
        "5. Section X.C — Zone 3: Commercial Center."
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
