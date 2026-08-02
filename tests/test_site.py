from __future__ import annotations

import pytest

from src.schemas.property import (
    DevelopmentSite,
    PropertyRecord,
)

from src.agent.orchestrator import (
    resolve_property_zoning,
)

def make_property(
    block: str,
    lot: str,
    area: float | None,
) -> PropertyRecord:
    return PropertyRecord(
        normalized_address=(
            f"Block {block} Lot {lot}"
        ),
        latitude=None,
        longitude=None,
        block=block,
        lot=lot,
        lot_area_sqft=area,
        lot_width_ft=None,
        lot_depth_ft=None,
        parcel_geometry=None,
        source_name="test",
        source_timestamp=None,
    )


def test_development_site_combined_area() -> None:
    parcel_1 = make_property(
        block="100",
        lot="1",
        area=6000,
    )

    parcel_2 = make_property(
        block="100",
        lot="2",
        area=9000,
    )

    site = DevelopmentSite.from_parcels(
        [
            parcel_1,
            parcel_2,
        ]
    )

    assert site.combined_area_sqft == 15000
    assert len(site.parcels) == 2


def test_development_site_rejects_duplicate_parcels() -> None:
    parcel_1 = make_property(
        block="100",
        lot="1",
        area=6000,
    )

    parcel_2 = make_property(
        block="100",
        lot="1",
        area=6000,
    )

    with pytest.raises(ValueError):
        DevelopmentSite.from_parcels(
            [
                parcel_1,
                parcel_2,
            ]
        )


def test_development_site_rejects_missing_area() -> None:
    parcel = make_property(
        block="100",
        lot="1",
        area=None,
    )

    with pytest.raises(ValueError):
        DevelopmentSite.from_parcels(
            [
                parcel,
            ]
        )



@pytest.mark.live_network
def test_26_cator_ave_lot_dimensions():
    property_record, zoning_record = (
        resolve_property_zoning(
            "26 Cator Ave, Jersey City, NJ"
        )
    )

    assert property_record.block == "28903"
    assert property_record.lot == "12"

    assert property_record.lot_width_ft == pytest.approx(
        40.46,
        abs=0.01,
    )

    assert property_record.lot_depth_ft == pytest.approx(
        104.93,
        abs=0.01,
    )

    assert zoning_record is not None
