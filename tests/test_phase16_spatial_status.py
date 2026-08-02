from datetime import datetime, timezone

from src.schemas.regulatory_routing import (
    SpatialFeatureMatch,
    SpatialQueryStatus,
    SpatialRestrictionResult,
)


def _result(status, count=0):
    return SpatialRestrictionResult(
        restriction_type="historic",
        status=status,
        query_succeeded=status in {
            SpatialQueryStatus.INTERSECTED,
            SpatialQueryStatus.NOT_DETECTED,
        },
        feature_count=count,
        intersecting_features=(
            [SpatialFeatureMatch(feature_id="1", name="Historic District")]
            if count
            else []
        ),
        source_layer="Official layer",
        source_layer_url_internal="https://example.gov/internal",
        queried_at=datetime.now(timezone.utc),
        error_type="Timeout" if status is SpatialQueryStatus.QUERY_FAILED else None,
        error_message="timed out" if status is SpatialQueryStatus.QUERY_FAILED else None,
    )


def test_spatial_four_state_serialization_excludes_internal_url():
    for status, count in (
        (SpatialQueryStatus.INTERSECTED, 1),
        (SpatialQueryStatus.NOT_DETECTED, 0),
        (SpatialQueryStatus.QUERY_FAILED, 0),
        (SpatialQueryStatus.NOT_QUERIED, 0),
    ):
        payload = _result(status, count).model_dump(mode="json")
        assert payload["status"] == status.value
        assert payload["feature_count"] == count
        assert "source_layer_url_internal" not in payload


def test_failure_is_not_serialized_as_not_detected():
    payload = _result(SpatialQueryStatus.QUERY_FAILED).model_dump(mode="json")
    assert payload["status"] == "query_failed"
    assert payload["query_succeeded"] is False
