from __future__ import annotations

from shapely.geometry import shape


class GeometryError(RuntimeError):
    """Raised when parcel geometry cannot be used."""


def get_representative_point(
    parcel_geometry: dict,
) -> tuple[float, float]:
    """
    Convert GeoJSON parcel geometry into an interior point.

    Returns:
        latitude, longitude
    """

    if not parcel_geometry:
        raise GeometryError(
            "Parcel geometry is missing."
        )

    geometry = shape(parcel_geometry)

    if geometry.is_empty:
        raise GeometryError(
            "Parcel geometry is empty."
        )

    if not geometry.is_valid:
        raise GeometryError(
            "Parcel geometry is invalid."
        )

    point = geometry.representative_point()

    latitude = float(point.y)
    longitude = float(point.x)

    return latitude, longitude