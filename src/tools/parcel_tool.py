from __future__ import annotations

import requests


PARCEL_API_URL = (
    "https://data.jerseycitynj.gov/api/explore/v2.1/catalog/"
    "datasets/jersey-city-parcels/records"
)

REQUEST_TIMEOUT_SECONDS = 20

SQFT_PER_ACRE = 43560.0


class ParcelResolutionError(RuntimeError):
    """Base exception for parcel resolution errors."""


class ParcelNotFoundError(ParcelResolutionError):
    """Raised when no parcel contains the supplied point."""


class AmbiguousParcelError(ParcelResolutionError):
    """Raised when multiple parcels match the supplied point."""


class ParcelServiceUnavailableError(ParcelResolutionError):
    """Raised when the official parcel service cannot be reached."""


class ParcelServiceResponseError(ParcelResolutionError):
    """Raised when the official parcel service response is invalid."""


def _extract_geometry(geo_shape: dict | None) -> dict | None:
    """
    Normalize the API geometry output.

    The source may return:
        GeoJSON Feature
    or:
        raw geometry
    """
    if not geo_shape:
        return None

    if geo_shape.get("type") == "Feature":
        return geo_shape.get("geometry")

    return geo_shape


def _calculate_lot_area_sqft(record: dict) -> float | None:
    """
    Convert the source CACRES field into square feet.
    """
    cacres = record.get("cacres")

    if cacres in (None, ""):
        return None

    try:
        return round(float(cacres) * SQFT_PER_ACRE, 2)
    except (TypeError, ValueError):
        return None


def resolve_parcel(
    latitude: float,
    longitude: float,
) -> dict:
    """
    Resolve latitude/longitude to a Jersey City parcel.

    Returns:
        {
            "block": "...",
            "lot": "...",
            "lot_area_sqft": ...,
            "geometry": {...}
        }
    """
    if not -90 <= latitude <= 90:
        raise ValueError(
            f"Invalid latitude: {latitude}"
        )

    if not -180 <= longitude <= 180:
        raise ValueError(
            f"Invalid longitude: {longitude}"
        )

    point_wkt = (
        f"POINT({longitude:.8f} {latitude:.8f})"
    )

    where_clause = (
        f"intersects("
        f"geo_shape, "
        f"geom'{point_wkt}'"
        f")"
    )

    params = {
        "where": where_clause,
        "limit": 5,
    }

    try:
        response = requests.get(
            PARCEL_API_URL,
            params=params,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise ParcelServiceUnavailableError(
            "Parcel API request failed."
        ) from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise ParcelServiceResponseError(
            "Parcel API returned invalid JSON."
        ) from exc
    if not isinstance(payload, dict):
        raise ParcelServiceResponseError(
            "Parcel API returned a non-object JSON response."
        )
    if payload.get("error"):
        raise ParcelServiceResponseError(
            f"Parcel API returned an error payload: {payload['error']!r}"
        )
    results = payload.get("results", [])
    if not isinstance(results, list):
        raise ParcelServiceResponseError(
            "Parcel API returned an invalid results value."
        )

    if len(results) == 0:
        raise ParcelNotFoundError(
            "No parcel found for coordinates: "
            f"latitude={latitude}, "
            f"longitude={longitude}"
        )

    if len(results) > 1:
        matches = [
            {
                "block": item.get("block"),
                "lot": item.get("lot"),
            }
            for item in results
        ]

        raise AmbiguousParcelError(
            "Multiple parcels matched the point: "
            f"{matches}"
        )

    record = results[0]
    if not isinstance(record, dict):
        raise ParcelServiceResponseError(
            "Parcel API returned an invalid parcel record."
        )

    block = record.get("block")
    lot = record.get("lot")

    return {
        "block": str(block) if block is not None else None,
        "lot": str(lot) if lot is not None else None,
        "lot_area_sqft": _calculate_lot_area_sqft(record),
        "geometry": _extract_geometry(
            record.get("geo_shape")
        ),
    }
