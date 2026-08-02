from shapely.geometry import LineString, Polygon, mapping

from src.spatial.crs import PROJECTED_CRS, SpatialCRSError
from src.spatial.frontage_resolver import resolve_parcel_frontages
from src.spatial.models import SpatialFeatureMatch


def _row(feature_id, street, line):
    return SpatialFeatureMatch(feature_id=feature_id, geometry=mapping(line), street_name=street, source_id="official-row", source_crs=PROJECTED_CRS, qa_status="verified")


def test_frontage_uses_row_adjacency_and_ignores_short_chamfer():
    parcel = Polygon([(0, 0), (100, 0), (100, 95), (95, 100), (0, 100)])
    rows = [_row("south", "Main Street", LineString([(0, -0.2), (100, -0.2)])), _row("chamfer", "Tiny Place", LineString([(100, 95), (95, 100)]))]
    result = resolve_parcel_frontages(parcel_geometry=mapping(parcel), parcel_crs=PROJECTED_CRS, row_geometries=rows, address_street="Main St", minimum_frontage_length_ft=8)
    assert len(result) == 1
    assert result[0].street_name == "Main Street"
    assert result[0].frontage_type == "primary"


def test_frontage_rejects_crs_mismatch():
    import pytest
    with pytest.raises(SpatialCRSError):
        resolve_parcel_frontages(parcel_geometry=mapping(Polygon([(0,0),(1,0),(1,1),(0,1)])), parcel_crs="EPSG:4326", row_geometries=[])
