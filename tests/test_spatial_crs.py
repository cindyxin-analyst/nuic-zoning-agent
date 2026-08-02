import math

from shapely.geometry import Point, shape, mapping

from src.spatial.crs import PROJECTED_CRS, to_projected_feet, to_wgs84


def test_wgs84_round_trip_and_feet_distance_near_jersey_city():
    first = mapping(Point(-74.0430, 40.7178))
    second = mapping(Point(-74.0420, 40.7178))
    projected_first = shape(to_projected_feet(first))
    projected_second = shape(to_projected_feet(second))
    assert 250 < projected_first.distance(projected_second) < 310
    round_trip = shape(to_wgs84(mapping(projected_first), source_crs=PROJECTED_CRS))
    assert math.isclose(round_trip.x, -74.0430, abs_tol=1e-7)
    assert math.isclose(round_trip.y, 40.7178, abs_tol=1e-7)
