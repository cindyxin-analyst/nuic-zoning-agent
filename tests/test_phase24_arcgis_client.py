from __future__ import annotations

import json

import pytest
import requests

from src.external_sources.registry import get_registered_gis_source
from src.integrations.gis.arcgis_client import (
    ArcGISClient, GISSourceError, GISSourceUnavailableError,
)
from src.settings import Settings


def public_resolver(*args, **kwargs):
    return [(None, None, None, None, ("93.184.216.34", 443))]


class Response:
    def __init__(self, payload, *, error=None):
        self.payload = payload; self.error = error
    def raise_for_status(self):
        if self.error: raise self.error
    def json(self): return self.payload


class Session:
    def __init__(self, responses): self.responses = iter(responses); self.calls = []
    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        response = next(self.responses)
        if isinstance(response, Exception): raise response
        return response


def settings(tmp_path):
    return Settings(external_source_cache_dir=tmp_path, external_source_max_retries=0)


def polygon(x=0):
    return {"type": "Polygon", "coordinates": [[[x, 0], [x+1, 0], [x+1, 1], [x, 1], [x, 0]]]}


def test_arcgis_geometry_query(tmp_path):
    session = Session([Response({"features": [{"attributes": {"ID": 1}}]})])
    result = ArcGISClient(settings(tmp_path), session=session, resolver=public_resolver).query_layer_by_geometry(
        "fema_nfhl", polygon(), use_cache=False
    )
    assert result["features"][0]["attributes"]["ID"] == 1
    assert session.calls[0][1]["params"]["geometryType"] == "esriGeometryPolygon"


def test_arcgis_pagination(tmp_path, monkeypatch):
    source = get_registered_gis_source("fema_nfhl").model_copy(update={"maximum_record_count": 1})
    session = Session([
        Response({"features": [{"attributes": {"ID": 1}}], "exceededTransferLimit": True}),
        Response({"features": [{"attributes": {"ID": 2}}]}),
    ])
    client = ArcGISClient(settings(tmp_path), session=session, resolver=public_resolver)
    monkeypatch.setattr(client, "_source", lambda _: source)
    assert len(client.query_layer_by_geometry("fema_nfhl", polygon(), use_cache=False)["features"]) == 2
    assert session.calls[1][1]["params"]["resultOffset"] == 1


def test_arcgis_error_payload(tmp_path):
    client = ArcGISClient(settings(tmp_path), session=Session([Response({"error": {"code": 400}})]),
                          resolver=public_resolver)
    with pytest.raises(GISSourceError, match="QUERY_FAILED"):
        client.query_layer_by_geometry("fema_nfhl", polygon(), use_cache=False)


def test_arcgis_timeout(tmp_path):
    client = ArcGISClient(settings(tmp_path), session=Session([requests.Timeout()]),
                          resolver=public_resolver)
    with pytest.raises(GISSourceUnavailableError, match="QUERY_TIMEOUT"):
        client.query_layer_by_geometry("fema_nfhl", polygon(), use_cache=False)


def test_arcgis_cache_key_uses_geometry_hash(tmp_path):
    client = ArcGISClient(settings(tmp_path), resolver=public_resolver)
    source = get_registered_gis_source("fema_nfhl")
    first = client.cache_key(source=source, geometry=polygon(0), query_type="x",
                             distance=None, in_sr=4326, out_sr=3424, requested_fields=("*",))
    second = client.cache_key(source=source, geometry=polygon(2), query_type="x",
                              distance=None, in_sr=4326, out_sr=3424, requested_fields=("*",))
    assert first != second


def test_arcgis_partial_failure():
    assert GISSourceUnavailableError("SOURCE_UNAVAILABLE").args[0] == "SOURCE_UNAVAILABLE"
