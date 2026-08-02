from __future__ import annotations

from typing import Any

import pytest
import requests

from src.tools.address_tool import (
    AddressServiceResponseError,
    AddressServiceUnavailableError,
    _add_jersey_city_context,
    resolve_address,
)
from src.tools.parcel_tool import (
    AmbiguousParcelError,
    ParcelNotFoundError,
    ParcelServiceResponseError,
    ParcelServiceUnavailableError,
    resolve_parcel,
)


class FakeResponse:
    def __init__(self, payload: Any = None, *, json_error: bool = False) -> None:
        self.payload = payload
        self.json_error = json_error

    def raise_for_status(self) -> None:
        return None

    def json(self) -> Any:
        if self.json_error:
            raise ValueError("invalid JSON")
        return self.payload


@pytest.mark.parametrize(
    "value,expected",
    [
        ("2859 Kennedy Blvd", "2859 Kennedy Blvd, Jersey City, NJ"),
        ("127-129  Warner Ave", "127-129 Warner Ave, Jersey City, NJ"),
        ("740 ROUTE 440, Jersey City", "740 ROUTE 440, Jersey City, NJ"),
        ("59 Hancock Ave, Jersey City, NJ", "59 Hancock Ave, Jersey City, NJ"),
    ],
)
def test_address_context_preserves_semantic_components(
    value: str, expected: str
) -> None:
    assert _add_jersey_city_context(value) == expected


def test_geocoder_contract_parses_candidate(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "candidates": [
            {
                "address": "2859 John F Kennedy Blvd, Jersey City, New Jersey, 07306",
                "score": 100,
                "location": {"x": -74.0651, "y": 40.7319},
            }
        ]
    }
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: FakeResponse(payload))
    result = resolve_address("2859 Kennedy Blvd")
    assert result["latitude"] == 40.7319
    assert result["longitude"] == -74.0651


@pytest.mark.parametrize(
    "response",
    [
        FakeResponse(json_error=True),
        FakeResponse({"error": {"code": 500, "message": "Service error"}}),
        FakeResponse({"candidates": {}}),
    ],
)
def test_geocoder_rejects_invalid_service_payloads(
    monkeypatch: pytest.MonkeyPatch, response: FakeResponse
) -> None:
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: response)
    with pytest.raises(AddressServiceResponseError):
        resolve_address("2859 Kennedy Blvd")


def test_geocoder_distinguishes_unavailable_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*args: object, **kwargs: object) -> FakeResponse:
        raise requests.ConnectionError("blocked")

    monkeypatch.setattr(requests, "get", fail)
    with pytest.raises(AddressServiceUnavailableError):
        resolve_address("2859 Kennedy Blvd")


def test_parcel_contract_parses_one_record(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "results": [
            {
                "block": "10601",
                "lot": "48",
                "cacres": 0.1,
                "geo_shape": {"type": "Polygon", "coordinates": []},
            }
        ]
    }
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: FakeResponse(payload))
    result = resolve_parcel(40.7319, -74.0651)
    assert (result["block"], result["lot"]) == ("10601", "48")
    assert result["lot_area_sqft"] == 4356.0


@pytest.mark.parametrize(
    "payload,error_type",
    [
        ({"results": []}, ParcelNotFoundError),
        ({"results": [{}, {}]}, AmbiguousParcelError),
        ({"error": {"message": "query failed"}}, ParcelServiceResponseError),
        ({"results": {}}, ParcelServiceResponseError),
    ],
)
def test_parcel_response_outcomes_are_distinct(
    monkeypatch: pytest.MonkeyPatch,
    payload: dict[str, object],
    error_type: type[Exception],
) -> None:
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: FakeResponse(payload))
    with pytest.raises(error_type):
        resolve_parcel(40.7319, -74.0651)


def test_parcel_distinguishes_unavailable_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*args: object, **kwargs: object) -> FakeResponse:
        raise requests.Timeout("timeout")

    monkeypatch.setattr(requests, "get", fail)
    with pytest.raises(ParcelServiceUnavailableError):
        resolve_parcel(40.7319, -74.0651)
