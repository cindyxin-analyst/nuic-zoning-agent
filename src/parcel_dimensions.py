"""
Jersey City parcel lot-dimension lookup.

This module queries the Jersey City Parcel_2024 ArcGIS FeatureServer
using a parcel block and lot number, retrieves the M4_Lot_Desc field,
and parses values such as:

    40.46X104.93

into:

    lot_width_ft = 40.46
    lot_depth_ft = 104.93
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import requests


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# ArcGIS configuration
# ---------------------------------------------------------------------------

PARCEL_2024_LAYER_URL = (
    "https://services2.arcgis.com/"
    "UXbywc7dSkfgdPp4/arcgis/rest/services/"
    "Parcel_2024/FeatureServer/0"
)

PARCEL_2024_QUERY_URL = f"{PARCEL_2024_LAYER_URL}/query"

SOURCE_NAME = "Jersey City Parcel 2024 ArcGIS Layer"


# ---------------------------------------------------------------------------
# Custom exception
# ---------------------------------------------------------------------------

class ParcelDimensionsError(RuntimeError):
    """
    Raised when the ArcGIS parcel-dimension request cannot be completed.
    """


# ---------------------------------------------------------------------------
# Utility functions
# ---------------------------------------------------------------------------

def _escape_arcgis_sql_string(value: str) -> str:
    """
    Escape apostrophes before inserting a value into an ArcGIS SQL
    where clause.

    Example:
        O'Brien -> O''Brien
    """

    return str(value).replace("'", "''")


def _normalize_identifier(value: Any) -> str:
    """
    Normalize block and lot values for comparison.

    Examples:
        12      -> "12"
        " 12 "  -> "12"
        12.0    -> "12"
    """

    if value is None:
        return ""

    text = str(value).strip()

    if re.fullmatch(r"\d+\.0+", text):
        text = text.split(".", maxsplit=1)[0]

    return text


def _empty_result(
    block: str,
    lot: str,
) -> dict[str, Any]:
    """
    Return a consistent empty result when no matching record is found.
    """

    return {
        "block": _normalize_identifier(block),
        "lot": _normalize_identifier(lot),
        "lot_description": None,
        "lot_width_ft": None,
        "lot_depth_ft": None,
        "object_id": None,
        "parcel_address": None,
        "source_name": SOURCE_NAME,
        "source_url": PARCEL_2024_LAYER_URL,
    }


# ---------------------------------------------------------------------------
# Lot-description parser
# ---------------------------------------------------------------------------

def parse_lot_description(
    lot_description: Any,
) -> tuple[float | None, float | None]:
    """
    Parse a Jersey City lot-description value.

    Supported examples:
        40.46X104.93
        40.46 X 104.93
        25x100
        25 X 100
        25' X 100'
        25 FT X 100 FT
        25 × 100

    Returns:
        tuple:
            (
                lot_width_ft,
                lot_depth_ft,
            )

    Unsupported or missing values return:
        (None, None)
    """

    if lot_description is None:
        return None, None

    value = str(lot_description).strip()

    if not value:
        return None, None

    normalized_value = (
        value
        .replace(",", "")
        .replace("×", "X")
        .replace("′", "'")
        .replace("’", "'")
        .replace("“", '"')
        .replace("”", '"')
    )

    pattern = re.compile(
        r"""
        (?P<width>\d+(?:\.\d+)?)
        \s*
        (?:
            FT
            | FEET
            | FOOT
            | '
        )?
        \s*
        [Xx]
        \s*
        (?P<depth>\d+(?:\.\d+)?)
        \s*
        (?:
            FT
            | FEET
            | FOOT
            | '
        )?
        """,
        flags=re.IGNORECASE | re.VERBOSE,
    )

    match = pattern.search(normalized_value)

    if match is None:
        logger.warning(
            "Unable to parse lot description: %r",
            lot_description,
        )
        return None, None

    try:
        lot_width_ft = float(match.group("width"))
        lot_depth_ft = float(match.group("depth"))
    except (TypeError, ValueError):
        return None, None

    if lot_width_ft <= 0 or lot_depth_ft <= 0:
        return None, None

    return lot_width_ft, lot_depth_ft


# ---------------------------------------------------------------------------
# ArcGIS query helpers
# ---------------------------------------------------------------------------

def _request_features(
    where_clause: str,
    timeout_seconds: float,
    session: requests.Session | None = None,
) -> list[dict[str, Any]]:
    """
    Send a query to the Jersey City Parcel_2024 ArcGIS layer.
    """

    params = {
        "where": where_clause,
        "outFields": (
            "OBJECTID,"
            "M4_Block,"
            "M4_Lot,"
            "M4_Location,"
            "M4_Lot_Desc,"
            "M4_Bldg_Desc"
        ),
        "returnGeometry": "false",
        "f": "json",
    }

    http_client = session or requests

    try:
        response = http_client.get(
            PARCEL_2024_QUERY_URL,
            params=params,
            timeout=timeout_seconds,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise ParcelDimensionsError(
            "Unable to connect to the Jersey City Parcel_2024 "
            f"ArcGIS service: {exc}"
        ) from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise ParcelDimensionsError(
            "The Jersey City parcel service returned an invalid "
            "JSON response."
        ) from exc

    arcgis_error = payload.get("error")

    if arcgis_error:
        error_code = arcgis_error.get("code")
        error_message = arcgis_error.get(
            "message",
            "Unknown ArcGIS error",
        )
        error_details = arcgis_error.get("details", [])

        raise ParcelDimensionsError(
            "Jersey City Parcel_2024 ArcGIS query failed. "
            f"Code: {error_code}. "
            f"Message: {error_message}. "
            f"Details: {error_details}"
        )

    features = payload.get("features", [])

    if not isinstance(features, list):
        raise ParcelDimensionsError(
            "Unexpected ArcGIS response: 'features' is not a list."
        )

    return features


def _find_exact_feature(
    features: list[dict[str, Any]],
    block: str,
    lot: str,
) -> dict[str, Any] | None:
    """
    Select the feature whose M4_Block and M4_Lot exactly match the
    requested parcel identifiers.
    """

    requested_block = _normalize_identifier(block)
    requested_lot = _normalize_identifier(lot)

    for feature in features:
        attributes = feature.get("attributes", {})

        feature_block = _normalize_identifier(
            attributes.get("M4_Block")
        )
        feature_lot = _normalize_identifier(
            attributes.get("M4_Lot")
        )

        if (
            feature_block == requested_block
            and feature_lot == requested_lot
        ):
            return feature

    if features:
        # The server already filtered by block and lot. If formatting
        # differences prevent an exact match, return the first result.
        return features[0]

    return None


# ---------------------------------------------------------------------------
# Public lookup function
# ---------------------------------------------------------------------------

def fetch_lot_dimensions(
    block: str | int,
    lot: str | int,
    timeout_seconds: float = 20.0,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """
    Retrieve lot width and depth for a Jersey City parcel.

    Args:
        block:
            Jersey City parcel block number.

        lot:
            Jersey City parcel lot number.

        timeout_seconds:
            HTTP timeout in seconds.

        session:
            Optional requests.Session, mainly useful for testing or
            connection reuse.

    Returns:
        A dictionary such as:

        {
            "block": "28903",
            "lot": "12",
            "lot_description": "40.46X104.93",
            "lot_width_ft": 40.46,
            "lot_depth_ft": 104.93,
            "object_id": 50838,
            "parcel_address": "26 CATOR AVE.",
            "source_name": "Jersey City Parcel 2024 ArcGIS Layer",
            "source_url": ".../FeatureServer/0"
        }

        If no matching record is found, dimension values will be None.

    Raises:
        ValueError:
            If block or lot is missing.

        ParcelDimensionsError:
            If the ArcGIS request fails.
    """

    normalized_block = _normalize_identifier(block)
    normalized_lot = _normalize_identifier(lot)

    if not normalized_block:
        raise ValueError("Parcel block cannot be empty.")

    if not normalized_lot:
        raise ValueError("Parcel lot cannot be empty.")

    escaped_block = _escape_arcgis_sql_string(
        normalized_block
    )
    escaped_lot = _escape_arcgis_sql_string(
        normalized_lot
    )

    # Most assessor block and lot fields are strings.
    string_where_clause = (
        f"M4_Block = '{escaped_block}' "
        f"AND M4_Lot = '{escaped_lot}'"
    )

    logger.debug(
        "Querying parcel dimensions with where clause: %s",
        string_where_clause,
    )

    features = _request_features(
        where_clause=string_where_clause,
        timeout_seconds=timeout_seconds,
        session=session,
    )

    # Fallback in case the ArcGIS fields are numeric rather than strings.
    if (
        not features
        and normalized_block.isdigit()
        and normalized_lot.isdigit()
    ):
        numeric_where_clause = (
            f"M4_Block = {int(normalized_block)} "
            f"AND M4_Lot = {int(normalized_lot)}"
        )

        logger.debug(
            "String query returned no records. "
            "Trying numeric where clause: %s",
            numeric_where_clause,
        )

        features = _request_features(
            where_clause=numeric_where_clause,
            timeout_seconds=timeout_seconds,
            session=session,
        )

    if not features:
        logger.warning(
            "No Parcel_2024 record found for block=%s, lot=%s",
            normalized_block,
            normalized_lot,
        )
        return _empty_result(
            block=normalized_block,
            lot=normalized_lot,
        )

    feature = _find_exact_feature(
        features=features,
        block=normalized_block,
        lot=normalized_lot,
    )

    if feature is None:
        return _empty_result(
            block=normalized_block,
            lot=normalized_lot,
        )

    attributes = feature.get("attributes", {})

    lot_description = attributes.get("M4_Lot_Desc")

    lot_width_ft, lot_depth_ft = parse_lot_description(
        lot_description
    )

    return {
        "block": _normalize_identifier(
            attributes.get("M4_Block")
        ) or normalized_block,
        "lot": _normalize_identifier(
            attributes.get("M4_Lot")
        ) or normalized_lot,
        "lot_description": lot_description,
        "lot_width_ft": lot_width_ft,
        "lot_depth_ft": lot_depth_ft,
        "object_id": attributes.get("OBJECTID"),
        "parcel_address": attributes.get("M4_Location"),
        "building_description": attributes.get(
            "M4_Bldg_Desc"
        ),
        "source_name": SOURCE_NAME,
        "source_url": PARCEL_2024_LAYER_URL,
    }


# ---------------------------------------------------------------------------
# Manual test
# ---------------------------------------------------------------------------

def main() -> None:
    """
    Run a manual test for 26 Cator Ave.

    Expected parcel:
        Block: 28903
        Lot:   12

    Expected lot description:
        40.46X104.93
    """

    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s: %(message)s",
    )

    try:
        result = fetch_lot_dimensions(
            block="28903",
            lot="12",
        )
    except (
        ValueError,
        ParcelDimensionsError,
    ) as exc:
        print(f"Error: {exc}")
        return

    print(
        json.dumps(
            result,
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()