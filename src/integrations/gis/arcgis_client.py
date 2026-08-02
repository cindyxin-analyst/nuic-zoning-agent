from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import time
from typing import Any

import requests

from src.external_sources.document_loader import _validate_host
from src.external_sources.models import RegisteredGISSource
from src.external_sources.registry import get_registered_gis_source
from src.settings import Settings, get_settings


class GISSourceError(RuntimeError): pass
class GISSourceUnavailableError(GISSourceError): pass
class GISQueryValidationError(GISSourceError): pass
class GISGeometryError(GISSourceError): pass
class GISProjectionError(GISSourceError): pass
class GISPaginationError(GISSourceError): pass


def _project_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _esri_geometry(geometry: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    kind = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if kind == "Point" and isinstance(coordinates, (list, tuple)) and len(coordinates) >= 2:
        return "esriGeometryPoint", {"x": coordinates[0], "y": coordinates[1]}
    if kind == "Polygon" and coordinates:
        return "esriGeometryPolygon", {"rings": coordinates}
    if kind == "MultiPolygon" and coordinates:
        rings = [ring for polygon in coordinates for ring in polygon]
        return "esriGeometryPolygon", {"rings": rings}
    if kind == "Envelope" and isinstance(coordinates, (list, tuple)) and len(coordinates) == 4:
        return "esriGeometryEnvelope", dict(zip(("xmin", "ymin", "xmax", "ymax"), coordinates))
    raise GISGeometryError("Unsupported or empty GIS query geometry.")


class ArcGISClient:
    """Registered-source ArcGIS adapter over Phase 23.5 transport/security/cache."""

    def __init__(self, settings: Settings | None = None, *, session: requests.Session | None = None,
                 resolver=None):
        self.settings = settings or get_settings()
        self.session = session or requests.Session()
        self.resolver = resolver

    def _source(self, source_id: str) -> RegisteredGISSource:
        try:
            source = get_registered_gis_source(source_id)
        except KeyError as exc:
            raise GISQueryValidationError(str(exc)) from exc
        if not source.enabled:
            raise GISSourceUnavailableError("SOURCE_DISABLED")
        return source

    def _request(self, source: RegisteredGISSource, endpoint: str,
                 params: dict[str, Any]) -> dict[str, Any]:
        url = f"{source.api_url.rstrip('/')}/{source.layer_id}/{endpoint.lstrip('/')}"
        _validate_host(url, source.allowed_domains, **(
            {"resolver": self.resolver} if self.resolver else {}
        ))
        timeout = source.timeout_override or self.settings.external_source_timeout_seconds
        for attempt in range(self.settings.external_source_max_retries + 1):
            try:
                response = self.session.get(url, params=params, timeout=(timeout, timeout))
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict):
                    raise GISQueryValidationError("ArcGIS response must be an object.")
                if payload.get("error"):
                    raise GISSourceError(f"QUERY_FAILED:{payload['error'].get('code', 'unknown')}")
                return payload
            except (requests.Timeout, TimeoutError) as exc:
                if attempt >= self.settings.external_source_max_retries:
                    raise GISSourceUnavailableError("QUERY_TIMEOUT") from exc
            except requests.RequestException as exc:
                if attempt >= self.settings.external_source_max_retries:
                    raise GISSourceUnavailableError("SOURCE_UNAVAILABLE") from exc
            if attempt < self.settings.external_source_max_retries:
                time.sleep(min(0.1 * 2 ** attempt, 1))
        raise GISSourceUnavailableError("SOURCE_UNAVAILABLE")

    def cache_key(self, *, source: RegisteredGISSource, geometry: dict[str, Any],
                  query_type: str, distance: float | None, in_sr: int, out_sr: int,
                  requested_fields: tuple[str, ...]) -> tuple[str, str]:
        geometry_hash = sha256(
            json.dumps(geometry, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        fingerprint = sha256(json.dumps({
            "source_id": source.source_id, "layer_id": source.layer_id,
            "geometry_hash": geometry_hash, "query_type": query_type,
            "distance": distance, "inSR": in_sr, "outSR": out_sr,
            "requested_fields": requested_fields,
            "valid_as_of": str(source.valid_as_of),
        }, sort_keys=True, default=str).encode()).hexdigest()
        return geometry_hash, fingerprint

    def _cache_path(self, fingerprint: str) -> Path:
        root = self.settings.external_source_cache_dir
        if not root.is_absolute(): root = _project_root() / root
        return root / "gis" / f"{fingerprint}.json"

    def query_layer_by_geometry(
        self, source_id: str, geometry: dict[str, Any], *, in_sr: int = 4326,
        out_sr: int = 4326, return_geometry: bool = True,
        requested_fields: tuple[str, ...] = ("*",), query_type: str = "polygon_intersection",
        distance: float | None = None, use_cache: bool = True,
    ) -> dict[str, Any]:
        source = self._source(source_id)
        geometry_type, esri = _esri_geometry(geometry)
        _, fingerprint = self.cache_key(
            source=source, geometry=geometry, query_type=query_type, distance=distance,
            in_sr=in_sr, out_sr=out_sr, requested_fields=requested_fields,
        )
        cache_path = self._cache_path(fingerprint)
        if use_cache and cache_path.is_file():
            try:
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                cached["cache_status"] = "last_valid_cache"
                cached.setdefault("warnings", []).append("Cached GIS response used; freshness confirmation required.")
                return cached
            except (OSError, json.JSONDecodeError):
                pass
        parameters: dict[str, Any] = {
            "f": "json", "where": "1=1", "geometry": json.dumps(esri),
            "geometryType": geometry_type, "inSR": in_sr, "outSR": out_sr,
            "spatialRel": "esriSpatialRelIntersects", "outFields": ",".join(requested_fields),
            "returnGeometry": str(return_geometry).lower(),
        }
        if distance is not None:
            parameters.update({"distance": distance, "units": "esriSRUnit_Foot"})
        try:
            features = self.paginate_layer_query(source, parameters)
            result = {
                "features": features, "complete": True, "source_id": source_id,
                "layer_id": source.layer_id, "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "request_fingerprint": fingerprint, "cache_status": "fresh", "warnings": [],
            }
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(json.dumps(result), encoding="utf-8")
            return result
        except GISSourceError:
            if cache_path.is_file():
                cached = json.loads(cache_path.read_text(encoding="utf-8"))
                cached["cache_status"] = "last_valid_cache"
                cached.setdefault("warnings", []).append("Source unavailable; last-valid cache used.")
                return cached
            raise

    def query_layer_by_point(self, source_id: str, point: dict[str, Any], **kwargs) -> dict[str, Any]:
        return self.query_layer_by_geometry(source_id, point, query_type="point", **kwargs)

    def query_layer_by_distance(self, source_id: str, geometry: dict[str, Any],
                                distance_ft: float, **kwargs) -> dict[str, Any]:
        if distance_ft < 0: raise GISQueryValidationError("Distance cannot be negative.")
        return self.query_layer_by_geometry(
            source_id, geometry, query_type="distance", distance=distance_ft, **kwargs
        )

    def query_layer_metadata(self, source_id: str) -> dict[str, Any]:
        source = self._source(source_id)
        return self._request(source, "", {"f": "json"})

    def paginate_layer_query(self, source: RegisteredGISSource,
                             base_params: dict[str, Any]) -> list[dict[str, Any]]:
        features: list[dict[str, Any]] = []
        offset = 0
        seen_offsets: set[int] = set()
        while True:
            if offset in seen_offsets: raise GISPaginationError("Pagination did not advance.")
            seen_offsets.add(offset)
            params = dict(base_params, resultOffset=offset,
                          resultRecordCount=source.maximum_record_count)
            payload = self._request(source, "query", params)
            page = payload.get("features")
            if not isinstance(page, list):
                raise GISQueryValidationError("ArcGIS features must be a list.")
            features.extend(page)
            exceeded = bool(payload.get("exceededTransferLimit"))
            if not exceeded: break
            if not page: raise GISPaginationError("Transfer limit exceeded with empty page.")
            offset += len(page)
            if offset > 1_000_000: raise GISPaginationError("ArcGIS pagination safety limit exceeded.")
        return features
