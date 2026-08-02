"""Query the Jersey City Zoning API for Case A.

Case:
285 Liberty Avenue, Jersey City, NJ

Purpose:
- Use the representative point returned by the Parcel API.
- Find the zoning polygon intersecting that point.
- Print the zoning result.
- Save the raw API response as validation evidence.

This is a Phase 2 validation query, not a production spatial pipeline.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import requests


# --------------------------------------------------
# API CONFIGURATION
# --------------------------------------------------

ZONING_URL = (
    "https://data.jerseycitynj.gov/"
    "api/explore/v2.1/catalog/datasets/"
    "zoning-map-20181/records"
)


# --------------------------------------------------
# CASE A COORDINATES
# --------------------------------------------------

# Coordinates returned by the Parcel API for Case A.
LONGITUDE = -74.0591751708
LATITUDE = 40.7471603761


# --------------------------------------------------
# OUTPUT PATH
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_PATH = (
    PROJECT_ROOT
    / "validation"
    / "case_A_base_zoning"
    / "evidence"
    / "zoning_api_response.json"
)


def get_actual_geometry_type(record: dict[str, Any]) -> str:
    """Return the actual geometry type inside geo_shape.geometry."""

    geo_shape = record.get("geo_shape")

    if not isinstance(geo_shape, dict):
        return "Not available"

    geometry = geo_shape.get("geometry")

    if not isinstance(geometry, dict):
        return "Not available"

    return str(
        geometry.get(
            "type",
            "Not available",
        )
    )


def get_geometry_container_type(record: dict[str, Any]) -> str:
    """Return the outer geo_shape type."""

    geo_shape = record.get("geo_shape")

    if not isinstance(geo_shape, dict):
        return "Not available"

    return str(
        geo_shape.get(
            "type",
            "Not available",
        )
    )


def save_response(data: dict[str, Any]) -> None:
    """Save raw API response as validation evidence."""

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
    """Run the Case A zoning API query."""

    # ODSQL spatial query.
    #
    # Important:
    # POINT order is:
    #
    # longitude latitude
    #
    # NOT:
    #
    # latitude longitude

    where_clause = (
        "intersects("
        "geo_shape, "
        f"geom'POINT({LONGITUDE} {LATITUDE})'"
        ")"
    )

    params = {
        "where": where_clause,
        "limit": 10,
    }

    print("=" * 72)
    print("Case A — Jersey City Zoning API Query")
    print("=" * 72)

    print()
    print("Case:")
    print("285 Liberty Avenue, Jersey City, NJ")

    print()
    print("Input coordinates:")
    print(f"Longitude: {LONGITUDE}")
    print(f"Latitude:  {LATITUDE}")

    print()
    print("Where clause:")
    print(where_clause)

    print()

    try:
        response = requests.get(
            ZONING_URL,
            params=params,
            timeout=30,
        )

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
        print("ERROR: Response was not valid JSON.")
        print(exc)
        return 1

    if not isinstance(data, dict):
        print()
        print(
            "ERROR: Expected a JSON object, "
            f"but received {type(data).__name__}."
        )
        return 1

    total_count = data.get("total_count")
    results = data.get("results")

    print()
    print("=" * 72)
    print("API RESULT")
    print("=" * 72)

    print()
    print(f"Total records returned: {total_count}")

    if not isinstance(results, list):
        print()
        print(
            "ERROR: API response does not contain "
            "a valid results list."
        )
        return 1

    if len(results) == 0:
        print()
        print("No zoning polygon was returned for this point.")

        save_response(data)

        print()
        print(f"Raw response saved to: {OUTPUT_PATH}")

        return 2

    print()
    print(f"Result list length: {len(results)}")

    if len(results) > 1:
        print()
        print(
            "WARNING: Multiple zoning records were returned. "
            "Do not automatically select the first record."
        )

    print()

    for index, record in enumerate(results, start=1):
        if not isinstance(record, dict):
            print(
                f"Result {index}: "
                "Unexpected non-object record."
            )
            continue

        zone = record.get("zone")
        replan = record.get("replan")
        name = record.get("name")
        adoption_date = record.get("adpt_date")

        container_type = get_geometry_container_type(
            record
        )

        geometry_type = get_actual_geometry_type(
            record
        )

        print("-" * 72)
        print(f"Result {index}")
        print("-" * 72)

        print(f"Zone:              {zone}")
        print(f"Replan:            {replan}")
        print(f"Name:              {name}")
        print(f"Adoption Date:     {adoption_date}")

        print(
            f"Geometry Container: {container_type}"
        )

        print(
            f"Actual Geometry:    {geometry_type}"
        )

        print()

    # Save raw result for evidence.
    save_response(data)

    print("=" * 72)
    print("RAW RESPONSE")
    print("=" * 72)

    print(
        json.dumps(
            data,
            indent=2,
            ensure_ascii=False,
        )
    )

    print()
    print("=" * 72)
    print("VALIDATION SUMMARY")
    print("=" * 72)

    first_record = results[0]

    if isinstance(first_record, dict):
        print(
            "Candidate Zone:",
            first_record.get("zone"),
        )

        print(
            "Redevelopment Flag:",
            first_record.get("replan"),
        )

        print(
            "Record Name:",
            first_record.get("name"),
        )

        print(
            "Adoption Date:",
            first_record.get("adpt_date"),
        )

        print(
            "Geometry Container:",
            get_geometry_container_type(first_record),
        )

        print(
            "Actual Geometry Type:",
            get_actual_geometry_type(first_record),
        )

    print()
    print(f"Raw response saved to: {OUTPUT_PATH}")

    print()
    print(
        "Next step: compare the API candidate zone with "
        "the Interactive Zoning Map result and the "
        "Official Zoning Map."
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())