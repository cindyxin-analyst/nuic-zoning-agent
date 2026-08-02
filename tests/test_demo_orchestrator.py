from __future__ import annotations

from typing import Any

import pytest
import requests

from src.agent.demo_orchestrator import (
    DemoLookupError,
    LAYER_CONFIGS,
    geocode_jersey_city_address,
    normalize_jersey_city_address,
    retrieve_live_zoning_context,
)


class FakeResponse:
    def __init__(self, payload: dict[str, Any], *, error: bool = False) -> None:
        self.payload = payload
        self.error = error

    def raise_for_status(self) -> None:
        if self.error:
            raise requests.HTTPError("service unavailable")

    def json(self) -> dict[str, Any]:
        return self.payload


class FakeSession:
    def __init__(self, layer_payloads: dict[str, Any] | None = None) -> None:
        self.calls: list[tuple[str, dict[str, Any], int]] = []
        self.layer_payloads = layer_payloads or {}

    def get(self, url: str, *, params: dict[str, Any], timeout: int) -> FakeResponse:
        self.calls.append((url, params, timeout))
        if "GeocodeServer" in url:
            return FakeResponse(
                {
                    "candidates": [
                        {
                            "address": "285 Liberty Ave, Jersey City, New Jersey, 07307",
                            "score": 99.4,
                            "location": {"x": -74.05, "y": 40.74},
                        }
                    ]
                }
            )
        for layer in LAYER_CONFIGS:
            if layer["url"] in url:
                payload = self.layer_payloads.get(layer["key"], {"features": []})
                if isinstance(payload, Exception):
                    return FakeResponse({}, error=True)
                return FakeResponse(payload)
        raise AssertionError(f"Unexpected URL: {url}")


def test_normalize_jersey_city_address_adds_context() -> None:
    assert normalize_jersey_city_address("285 Liberty Ave") == (
        "285 Liberty Ave, Jersey City, NJ"
    )
    assert normalize_jersey_city_address("285 Liberty Ave, Jersey City") == (
        "285 Liberty Ave, Jersey City, NJ"
    )
    with pytest.raises(ValueError):
        normalize_jersey_city_address("  ")


def test_geocoder_returns_score_and_coordinates() -> None:
    session = FakeSession()
    result = geocode_jersey_city_address("285 Liberty Ave", session=session)
    assert result["score"] == 99.4
    assert result["latitude"] == 40.74
    assert result["longitude"] == -74.05
    assert session.calls[0][1]["searchExtent"] == "-74.15,40.65,-74.00,40.80"


def test_low_confidence_geocoder_result_is_rejected() -> None:
    class LowScoreSession(FakeSession):
        def get(self, url: str, *, params: dict[str, Any], timeout: int) -> FakeResponse:
            return FakeResponse(
                {
                    "candidates": [
                        {
                            "address": "Possible match",
                            "score": 70,
                            "location": {"x": -74.05, "y": 40.74},
                        }
                    ]
                }
            )

    with pytest.raises(DemoLookupError, match="confidence threshold"):
        geocode_jersey_city_address("unclear address", session=LowScoreSession())


def test_live_context_queries_all_layers_and_isolates_layer_failure() -> None:
    session = FakeSession(
        {
            "base_zoning": {
                "features": [
                    {
                        "attributes": {
                            "ZONE": "R-1",
                            "REPLAN": "No",
                            "NAME": "One and Two Family Housing",
                            "LINK": "https://example.test/zoning",
                        }
                    }
                ]
            },
            "redevelopment_plan": {"features": []},
            "historic_district": requests.HTTPError("down"),
            "restaurant_overlay": {"features": [{"attributes": {"OBJECTID": 1}}]},
        }
    )
    result = retrieve_live_zoning_context("285 Liberty Ave", session=session)
    assert len(session.calls) == 7
    assert result["base_zoning"]["zone"] == "R-1"
    assert result["redevelopment_plan"]["plan"] is None
    assert result["historic_district"] is None
    assert result["overlays"] == ["Restaurant Overlay"]
    assert len(result["layer_matches"]) == 6
    assert any("Historic District could not be checked" in item for item in result["warnings"])
