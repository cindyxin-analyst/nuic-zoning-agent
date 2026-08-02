from shapely.geometry import LineString, mapping

from src.spatial.curb_distance import measure_curb_to_property_line
from src.spatial.models import ParcelFrontage, SpatialFeatureMatch
from src.spatial.crs import PROJECTED_CRS


def test_multiple_samples_and_minimum_controls_curb_distance():
    frontage = ParcelFrontage(frontage_id="f", geometry=mapping(LineString([(0,0),(100,0)])), length_ft=100, adjacency_status="verified", confidence="high")
    curb = SpatialFeatureMatch(feature_id="c", geometry=mapping(LineString([(0,-14),(100,-14)])), source_id="curb", source_crs=PROJECTED_CRS, qa_status="verified")
    result = measure_curb_to_property_line(frontage, [curb], [])
    assert len(result.samples) == 5
    assert result.controlling_distance_ft == 14
    assert result.controlling_distance_ft == result.minimum_valid_distance_ft
