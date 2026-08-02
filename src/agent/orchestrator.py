from __future__ import annotations

import logging

from src.schemas.property import (
    ParcelDimensionResult,
    ParcelDimensionSource,
    PropertyRecord,
    ZoningRecord,
)

from src.tools.address_tool import resolve_address
from src.tools.parcel_tool import resolve_parcel
from src.tools.zoning_tool import get_applicable_zoning

from src.parcel_dimensions import (
    ParcelDimensionsError,
    fetch_lot_dimensions,
)

from src.agent.feasibility_orchestrator import run_feasibility_analysis


logger = logging.getLogger(__name__)


def resolve_property(
    address: str,
) -> PropertyRecord:
    """
    Phase 3 pipeline:

    raw address
        -> normalized address
        -> latitude / longitude
        -> parcel
        -> lot dimensions
        -> PropertyRecord
    """

    # ------------------------------------------------------------------
    # Step 1: Resolve and normalize the address
    # ------------------------------------------------------------------

    address_result = resolve_address(
        address
    )

    # ------------------------------------------------------------------
    # Step 2: Resolve the parcel using latitude and longitude
    # ------------------------------------------------------------------

    parcel_result = resolve_parcel(
        latitude=address_result["latitude"],
        longitude=address_result["longitude"],
    )

    block = parcel_result["block"]
    lot = parcel_result["lot"]

    # ------------------------------------------------------------------
    # Step 3: Retrieve lot width and depth from Parcel_2024
    # ------------------------------------------------------------------

    lot_width_ft: float | None = None
    lot_depth_ft: float | None = None
    lot_description: str | None = None

    source_names = [
        "ArcGIS Geocoding Service",
        "Jersey City Open Data Parcels",
    ]

    if block is not None and lot is not None:
        try:
            dimension_result = fetch_lot_dimensions(
                block=str(block),
                lot=str(lot),
            )

            lot_width_ft = dimension_result.get(
                "lot_width_ft"
            )
            lot_depth_ft = dimension_result.get(
                "lot_depth_ft"
            )
            lot_description = dimension_result.get(
                "lot_description"
            )

            # Add the Parcel_2024 source only when a matching
            # lot-description record was found.
            if lot_description:
                source_names.append(
                    "Jersey City Parcel 2024 ArcGIS Layer"
                )

        except (
            ValueError,
            ParcelDimensionsError,
        ) as exc:
            # Lot dimensions are supplementary information.
            # A failure here should not stop the complete
            # property and zoning pipeline.
            logger.warning(
                "Could not retrieve lot dimensions for "
                "block=%s, lot=%s: %s",
                block,
                lot,
                exc,
            )

    # ------------------------------------------------------------------
    # Step 4: Build the PropertyRecord
    # ------------------------------------------------------------------

    return PropertyRecord(
        normalized_address=(
            address_result["normalized_address"]
        ),
        latitude=address_result["latitude"],
        longitude=address_result["longitude"],
        block=block,
        lot=lot,
        lot_area_sqft=parcel_result["lot_area_sqft"],
        lot_width_ft=lot_width_ft,
        lot_depth_ft=lot_depth_ft,
        parcel_geometry=parcel_result["geometry"],
        parcel_dimensions=ParcelDimensionResult(
            lot_width_ft=lot_width_ft,
            lot_depth_ft=lot_depth_ft,
            source=(
                ParcelDimensionSource.LOT_DESCRIPTION
                if lot_width_ft is not None and lot_depth_ft is not None
                else ParcelDimensionSource.UNRESOLVED
            ),
            calculation_method=(
                "Parsed width × depth from the official Parcel_2024 M4_Lot_Desc field."
                if lot_description
                else None
            ),
            source_ids=(
                [f"parcel_2024:{block}:{lot}"] if lot_description else []
            ),
            confidence=(
                "high"
                if lot_width_ft is not None and lot_depth_ft is not None
                else "low"
            ),
            warnings=(
                []
                if lot_width_ft is not None and lot_depth_ft is not None
                else ["Official recorded lot width/depth were not available."]
            ),
        ),
        source_name=" + ".join(source_names),
        source_timestamp=None,
    )


def resolve_property_zoning(
    address: str,
) -> tuple[
    PropertyRecord,
    ZoningRecord,
]:
    """
    Full Phase 3 + Phase 4 pipeline.

    Address
        -> PropertyRecord
        -> Parcel Geometry
        -> ZoningRecord
    """

    property_record = resolve_property(
        address
    )

    if not property_record.parcel_geometry:
        raise ValueError(
            "Property has no parcel geometry."
        )

    zoning_record = get_applicable_zoning(
        property_record.parcel_geometry
    )

    if zoning_record is None:
        raise RuntimeError(
            "get_applicable_zoning() returned None. "
            "Expected a ZoningRecord."
        )

    return (
        property_record,
        zoning_record,
    )
