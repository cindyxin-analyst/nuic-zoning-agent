from __future__ import annotations

from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from shapely.geometry import mapping, shape

from src.schemas.property_rules import RuleFinding, SourceCitation
from src.spatial.crs import PROJECTED_CRS
from src.spatial.models import CalculationInput, FrontSetbackResult


class StoryBand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    band_id: str
    min_story: int
    max_story: int | None = None
    front_rules: list[RuleFinding] = Field(default_factory=list)
    side_rules: list[RuleFinding] = Field(default_factory=list)
    rear_rules: list[RuleFinding] = Field(default_factory=list)
    depth_rules: list[RuleFinding] = Field(default_factory=list)


class StoryBandEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    band_id: str
    min_story: int
    max_story: int | None = None
    status: Literal["calculated", "conditional", "not_calculable"]
    buildable_geometry: dict | None = None
    buildable_area_sqft: float | None = None
    controlling_front_setbacks: dict[str, float] = Field(default_factory=dict)
    side_setbacks_ft: list[float] = Field(default_factory=list)
    rear_setback_ft: float | None = None
    calculation_steps: list[str] = Field(default_factory=list)
    dependencies: list[CalculationInput] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class NumericGeometryEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["calculated", "partially_calculated", "conditional", "not_calculable"]
    ground_floor: StoryBandEnvelope | None = None
    story_bands: list[StoryBandEnvelope] = Field(default_factory=list)
    maximum_ground_floor_footprint_sqft: float | None = None
    maximum_upper_floor_areas_sqft: dict[str, float] = Field(default_factory=dict)
    potential_gross_envelope_sqft: float | None = None
    excluded_areas_sqft: dict[str, float] = Field(default_factory=dict)
    source_citations: list[SourceCitation] = Field(default_factory=list)
    calculation_crs: str = PROJECTED_CRS
    calculation_method: str
    geometry_checksum: str | None = None
    unresolved_dependencies: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def calculate_numeric_geometry_envelope(
    *,
    parcel_geometry: dict,
    parcel_crs: str,
    front_setbacks: list[FrontSetbackResult],
    story_bands: list[StoryBand],
    selected_max_stories: int | None,
) -> NumericGeometryEnvelope:
    if parcel_crs.upper() != PROJECTED_CRS:
        raise ValueError(f"Envelope requires {PROJECTED_CRS} projected geometry")
    parcel = shape(parcel_geometry)
    if not parcel.is_valid:
        parcel = parcel.buffer(0)
    if parcel.is_empty:
        return NumericGeometryEnvelope(status="not_calculable", calculation_method="projected polygon operations", unresolved_dependencies=["valid parcel geometry"])
    unresolved = [
        item.frontage_id for item in front_setbacks if item.status != "verified"
    ]
    # A frontage-specific edge offset needs an edge-to-interior direction. Do not
    # silently replace it with a uniform parcel buffer.
    if front_setbacks and unresolved:
        return NumericGeometryEnvelope(
            status="conditional",
            calculation_method="frontage-specific projected polygon operations",
            geometry_checksum=sha256(parcel.wkb).hexdigest(),
            unresolved_dependencies=[f"verified front setback for {item}" for item in unresolved],
            warnings=["No approximate uniform inset was applied."],
        )
    if front_setbacks:
        return NumericGeometryEnvelope(
            status="not_calculable",
            calculation_method="frontage-specific projected polygon operations",
            geometry_checksum=sha256(parcel.wkb).hexdigest(),
            unresolved_dependencies=["verified inward direction for every frontage edge"],
            warnings=["A numeric setback exists, but its legal edge direction has not been bound to parcel topology."],
        )
    ground = StoryBandEnvelope(
        band_id="ground",
        min_story=1,
        max_story=1,
        status="calculated",
        buildable_geometry=mapping(parcel),
        buildable_area_sqft=parcel.area,
        calculation_steps=["Validated projected parcel polygon; no applicable setback geometry supplied."],
    )
    bands: list[StoryBandEnvelope] = []
    gross = 0.0
    if selected_max_stories is None:
        gross_value = None
        status = "partially_calculated"
        dependencies = ["selected canonical maximum stories"]
    else:
        dependencies = []
        for band in story_bands:
            if band.min_story > selected_max_stories:
                continue
            maximum = min(band.max_story or selected_max_stories, selected_max_stories)
            count = maximum - band.min_story + 1
            result = StoryBandEnvelope(
                band_id=band.band_id,
                min_story=band.min_story,
                max_story=maximum,
                status="calculated",
                buildable_geometry=mapping(parcel),
                buildable_area_sqft=parcel.area,
                calculation_steps=[f"{parcel.area:.3f} sqft × {count} applicable stories"],
            )
            bands.append(result)
            gross += parcel.area * count
        gross_value = gross
        status = "calculated"
    return NumericGeometryEnvelope(
        status=status,
        ground_floor=ground,
        story_bands=bands,
        maximum_ground_floor_footprint_sqft=parcel.area,
        maximum_upper_floor_areas_sqft={item.band_id: item.buildable_area_sqft for item in bands if item.buildable_area_sqft is not None},
        potential_gross_envelope_sqft=gross_value,
        calculation_method="audited story-band projected polygon operations",
        geometry_checksum=sha256(parcel.wkb).hexdigest(),
        unresolved_dependencies=dependencies,
    )
