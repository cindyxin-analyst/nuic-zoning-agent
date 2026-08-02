from shapely.geometry import Polygon, mapping

from src.geometry_envelope import StoryBand, calculate_numeric_geometry_envelope
from src.spatial.crs import PROJECTED_CRS


def test_story_band_gross_envelope_uses_actual_story_counts():
    result = calculate_numeric_geometry_envelope(
        parcel_geometry=mapping(Polygon([(0,0),(100,0),(100,50),(0,50)])),
        parcel_crs=PROJECTED_CRS,
        front_setbacks=[],
        story_bands=[StoryBand(band_id="1", min_story=1, max_story=1), StoryBand(band_id="2-5", min_story=2, max_story=5), StoryBand(band_id="6-10", min_story=6, max_story=10)],
        selected_max_stories=7,
    )
    assert result.status == "calculated"
    assert result.maximum_ground_floor_footprint_sqft == 5000
    assert result.potential_gross_envelope_sqft == 35000


def test_unverified_frontage_direction_fails_closed():
    from src.spatial.models import FrontSetbackResult
    setback = FrontSetbackResult(frontage_id="f", status="verified", required_facade_to_curb_width_ft=20, controlling_curb_to_property_line_distance_ft=14, required_property_line_setback_ft=6)
    result = calculate_numeric_geometry_envelope(parcel_geometry=mapping(Polygon([(0,0),(10,0),(10,10),(0,10)])), parcel_crs=PROJECTED_CRS, front_setbacks=[setback], story_bands=[], selected_max_stories=1)
    assert result.status == "not_calculable"
    assert "direction" in result.unresolved_dependencies[0]
