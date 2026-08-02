from __future__ import annotations

import re

import requests


GEOCODER_URL = (
    "https://geocode.arcgis.com/arcgis/rest/services/"
    "World/GeocodeServer/findAddressCandidates"
)

REQUEST_TIMEOUT_SECONDS = 20


class AddressResolutionError(RuntimeError):
    """Raised when an address cannot be reliably geocoded."""


class AddressServiceUnavailableError(AddressResolutionError):
    """Raised when the official geocoder cannot be reached."""


class AddressServiceResponseError(AddressResolutionError):
    """Raised when the official geocoder response is invalid."""


def _add_jersey_city_context(address: str) -> str:
    """
    Clean basic whitespace and add Jersey City / NJ context when missing.

    Examples:
        "2859 Kennedy Blvd"
        -> "2859 Kennedy Blvd, Jersey City, NJ"

        "2859 Kennedy Blvd, Jersey City"
        -> "2859 Kennedy Blvd, Jersey City, NJ"
    """
    cleaned = re.sub(r"\s+", " ", address).strip(" ,")

    if not cleaned:
        raise ValueError("Address cannot be empty.")

    lower_address = cleaned.lower()

    if "jersey city" not in lower_address:
        return f"{cleaned}, Jersey City, NJ"

    if (
        " nj" not in lower_address
        and "new jersey" not in lower_address
    ):
        return f"{cleaned}, NJ"

    return cleaned


def resolve_address(address: str) -> dict:
    """
    Resolve a raw address into a normalized address and coordinates.

    Returns:
        {
            "normalized_address": "...",
            "latitude": 40.xxxx,
            "longitude": -74.xxxx
        }
    """
    query_address = _add_jersey_city_context(address)

    params = {
        "SingleLine": query_address,
        "sourceCountry": "USA",
        "locationType": "rooftop",
        "maxLocations": 1,
        "outFields": "Addr_type",
        "forStorage": "false",
        "f": "json",
    }

    try:
        response = requests.get(
            GEOCODER_URL,
            params=params,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise AddressServiceUnavailableError(
            f"Geocoder request failed for address: {address}"
        ) from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise AddressServiceResponseError(
            f"Geocoder returned invalid JSON for address: {address}"
        ) from exc
    if not isinstance(payload, dict):
        raise AddressServiceResponseError(
            f"Geocoder returned a non-object JSON response for address: {address}"
        )
    if payload.get("error"):
        raise AddressServiceResponseError(
            f"Geocoder returned an ArcGIS error for address {address!r}: "
            f"{payload['error']!r}"
        )
    candidates = payload.get("candidates", [])
    if not isinstance(candidates, list):
        raise AddressServiceResponseError(
            f"Geocoder returned an invalid candidates value for address: {address}"
        )

    if not candidates:
        raise AddressResolutionError(
            f"No geocoding candidate found for: {address}"
        )

    candidate = candidates[0]
    if not isinstance(candidate, dict):
        raise AddressServiceResponseError(
            f"Geocoder returned an invalid candidate for address: {address}"
        )

    score = float(candidate.get("score", 0))

    if score < 90:
        raise AddressResolutionError(
            f"Low-confidence address match for '{address}'. "
            f"Candidate: {candidate.get('address')}, score: {score}"
        )

    location = candidate.get("location")

    if not location:
        raise AddressResolutionError(
            f"Geocoder returned no coordinates for: {address}"
        )

    try:
        normalized_address = str(candidate["address"])
        latitude = float(location["y"])
        longitude = float(location["x"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AddressServiceResponseError(
            f"Geocoder candidate fields are invalid for address: {address}"
        ) from exc
    return {
        "normalized_address": normalized_address,
        "latitude": latitude,
        "longitude": longitude,
    }


if __name__ == "__main__":
    test_address = "2859 Kennedy Blvd"

    result = resolve_address(test_address)

    print(result)
