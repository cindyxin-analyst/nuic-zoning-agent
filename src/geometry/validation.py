from __future__ import annotations
from dataclasses import dataclass
from hashlib import sha256
from shapely.geometry import Polygon, MultiPolygon, mapping, shape
from shapely.geometry.polygon import orient
from shapely.validation import make_valid
from src.spatial.environmental_geometry import project_environmental_geometry

@dataclass
class ValidatedParcelGeometry:
    geometry: dict
    geometry_hash: str
    calculation_crs: str
    warnings: list[str]
    has_holes: bool
    duplicate_vertices_removed: int
    sliver_edge_count: int


def remove_duplicate_vertices(polygon: Polygon):
    coords=list(polygon.exterior.coords); cleaned=[]; removed=0
    for point in coords:
        if cleaned and point==cleaned[-1]: removed+=1
        else: cleaned.append(point)
    if cleaned[0]!=cleaned[-1]: cleaned.append(cleaned[0])
    return Polygon(cleaned,[list(ring.coords) for ring in polygon.interiors]),removed


def validate_parcel_geometry(geometry, *, source_crs="EPSG:4326", repair=True, sliver_tolerance_ft=0.05):
    try: original=shape(geometry)
    except Exception as exc: raise ValueError("PARCEL_GEOMETRY_INVALID") from exc
    if original.is_empty: raise ValueError("PARCEL_GEOMETRY_MISSING")
    warnings=[]
    if isinstance(original,MultiPolygon): raise ValueError("PARCEL_GEOMETRY_MULTIPART")
    if not isinstance(original,Polygon): raise ValueError("PARCEL_GEOMETRY_INVALID")
    if not original.is_valid:
        if not repair: raise ValueError("PARCEL_GEOMETRY_INVALID")
        fixed=make_valid(original)
        if not isinstance(fixed,Polygon) or not fixed.is_valid or fixed.is_empty:
            raise ValueError("PARCEL_GEOMETRY_INVALID")
        original=fixed; warnings.append("Safe geometry repair applied with make_valid; original geometry lineage retained.")
    projected=mapping(original) if source_crs.upper()=="EPSG:3424" else project_environmental_geometry(mapping(original),source_crs=source_crs)
    polygon=orient(shape(projected),sign=1.0)
    polygon,removed=remove_duplicate_vertices(polygon)
    if removed: warnings.append(f"Removed {removed} consecutive duplicate vertices.")
    coords=list(polygon.exterior.coords)
    slivers=sum(1 for a,b in zip(coords,coords[1:]) if ((b[0]-a[0])**2+(b[1]-a[1])**2)**.5 < sliver_tolerance_ft)
    if slivers: warnings.append(f"Detected {slivers} sliver edges below {sliver_tolerance_ft} ft; they were not silently removed.")
    if polygon.interiors: warnings.append(f"Preserved {len(polygon.interiors)} polygon hole(s).")
    return ValidatedParcelGeometry(mapping(polygon),sha256(polygon.wkb).hexdigest(),"EPSG:3424",warnings,bool(polygon.interiors),removed,slivers)
