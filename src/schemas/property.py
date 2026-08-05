from __future__ import annotations

from enum import Enum
from typing import Literal
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from src.schemas.regulatory_routing import BaseZoningResult, SpatialRestrictionResult


class PropertyRecord(BaseModel):
    normalized_address: str

    latitude: float | None = None
    longitude: float | None = None

    block: str | None = None
    lot: str | None = None

    lot_area_sqft: float | None = Field(
        default=None,
        validation_alias=AliasChoices("lot_area_sqft", "parcel_area_sqft", "parcel_area"),
    )
    lot_width_ft: float | None = Field(
        default=None,
        validation_alias=AliasChoices("lot_width_ft", "actual_lot_width", "parcel_width"),
    )
    lot_depth_ft: float | None = Field(
        default=None,
        validation_alias=AliasChoices("lot_depth_ft", "actual_lot_depth", "parcel_depth"),
    )

    parcel_geometry: dict | None = Field(
        default=None, validation_alias=AliasChoices("parcel_geometry", "geometry")
    )
    parcel_dimensions: "ParcelDimensionResult | None" = None
    current_building_gfa_sqft: float | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "current_building_gfa_sqft", "current_gfa", "gross_floor_area_sqft"
        ),
    )

    source_name: str
    source_timestamp: str | None = None


class ParcelDimensionSource(str, Enum):
    OFFICIAL_RECORDED = "official_recorded"
    LOT_DESCRIPTION = "lot_description"
    PARCEL_GEOMETRY = "parcel_geometry"
    UNRESOLVED = "unresolved"


class ParcelDimensionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lot_width_ft: float | None = None
    lot_depth_ft: float | None = None
    frontage_lengths_ft: list[float] = Field(default_factory=list)
    frontage_streets: list[str] = Field(default_factory=list)
    is_corner_lot: bool | None = None
    is_through_lot: bool | None = None
    lot_classification: Literal[
        "interior", "corner", "through", "corner_through", "unresolved"
    ] = "unresolved"
    source: ParcelDimensionSource
    calculation_method: str | None = None
    source_ids: list[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"]
    warnings: list[str] = Field(default_factory=list)

class DevelopmentSite(BaseModel):
    parcels: list[PropertyRecord] = Field(
        min_length=1
    )

    combined_area_sqft: float


    @classmethod
    def from_parcels(
        cls,
        parcels: list[PropertyRecord],
    ) -> "DevelopmentSite":

        if not parcels:
            raise ValueError(
                "DevelopmentSite requires "
                "at least one parcel."
            )

        seen_parcels: set[
            tuple[str | None, str | None]
        ] = set()

        total_area = 0.0

        for parcel in parcels:
            parcel_key = (
                parcel.block,
                parcel.lot,
            )

            if parcel_key in seen_parcels:
                raise ValueError(
                    "Duplicate parcel found: "
                    f"Block {parcel.block}, "
                    f"Lot {parcel.lot}"
                )

            seen_parcels.add(parcel_key)

            if parcel.lot_area_sqft is None:
                raise ValueError(
                    "Cannot calculate combined area: "
                    f"Block {parcel.block}, "
                    f"Lot {parcel.lot} "
                    "has no lot area."
                )

            total_area += parcel.lot_area_sqft

        return cls(
            parcels=parcels,
            combined_area_sqft=round(
                total_area,
                2,
            ),
        )


class ZoningRecord(BaseModel):
    """
    Structured result of the Parcel -> Zoning phase.
    """

    base_zone: str | None = None

    redevelopment_plan: str | None = None

    subdistrict: str | None = None

    overlay_zones: list[str] = Field(
        default_factory=list
    )

    historic_district: str | None = None

    warnings: list[str] = Field(
        default_factory=list
    )

    source_names: list[str] = Field(
        default_factory=list
    )

    spatial_query_status: dict[str, str] = Field(
        default_factory=dict
    )

    base_zoning_result: BaseZoningResult | None = None
    historic_result: SpatialRestrictionResult | None = None
    overlay_result: SpatialRestrictionResult | None = None
