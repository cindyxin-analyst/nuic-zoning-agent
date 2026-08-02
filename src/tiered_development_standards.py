from __future__ import annotations

import logging
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


LOGGER = logging.getLogger(__name__)
RuleResolutionReason = Literal[
    "verified_direct_rule", "verified_tier_selected",
    "verified_conditional_scenarios", "source_not_retrieved",
    "table_not_parsed", "table_structure_ambiguous", "missing_lot_area",
    "missing_transit_proximity", "applicable_zone_unresolved",
    "source_grounding_failed", "validation_failed", "phase16_mapping_missing",
]


class HeightTier(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tier_id: str
    lot_area_min_sqft: float = Field(ge=0)
    lot_area_max_sqft: float | None = Field(default=None, ge=0)
    minimum_stories: int | None = Field(default=None, ge=0)
    minimum_height_ft: float | None = Field(default=None, ge=0)
    maximum_stories: int = Field(gt=0)
    maximum_height_ft: float = Field(gt=0)
    conditions: list[str] = Field(default_factory=list)
    source_id: str
    page_start: int = Field(ge=1)
    page_end: int | None = Field(default=None, ge=1)
    raw_excerpt: str
    normalized_table_excerpt: str

    @model_validator(mode="after")
    def validate_bounds(self) -> "HeightTier":
        if self.lot_area_max_sqft is not None and self.lot_area_min_sqft > self.lot_area_max_sqft:
            raise ValueError("lot area minimum exceeds maximum")
        if self.minimum_stories is not None and self.minimum_stories > self.maximum_stories:
            raise ValueError("minimum stories exceeds maximum stories")
        if self.minimum_height_ft is not None and self.minimum_height_ft > self.maximum_height_ft:
            raise ValueError("minimum height exceeds maximum height")
        return self


class TieredHeightStandard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    zone_name: str
    table_name: str | None = None
    table_number: str | None = None
    applicability_type: Literal["standard", "transit_proximity", "other_conditional"]
    transit_distance_ft: float | None = None
    transit_system: str | None = None
    applies_when_partly_or_wholly_within_distance: bool = False
    tiers: list[HeightTier] = Field(min_length=1)
    source_ids: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_non_overlapping_tiers(self) -> "TieredHeightStandard":
        ordered = sorted(self.tiers, key=lambda item: item.lot_area_min_sqft)
        for previous, current in zip(ordered, ordered[1:]):
            if previous.lot_area_max_sqft is None:
                raise ValueError("open-ended tier must be last")
            if current.lot_area_min_sqft <= previous.lot_area_max_sqft:
                raise ValueError("lot-area tiers overlap")
        return self


class DensityControlRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    land_use_area: str | None = None
    zone_name: str | None = None
    regulated_by_far: bool | None = None
    regulated_by_units_per_acre: bool | None = None
    alternative_control_method: str | None = None
    finding: str
    status: Literal["verified", "conditional", "unknown", "requires_review"]
    source_ids: list[str] = Field(min_length=1)


class HeightSelectionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    selection_status: Literal["selected", "multiple_scenarios", "not_selectable"]
    selected_scenario: Literal["standard", "transit_proximity"] | None = None
    selected_tier: HeightTier | None = None
    standard_scenario_tier: HeightTier | None = None
    transit_scenario_tier: HeightTier | None = None
    selection_basis: str
    missing_dependencies: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    rule_verified: bool = True
    parcel_application_verified: bool = False
    resolution_reason: RuleResolutionReason


def parse_lot_area_range(text: str) -> tuple[float, float | None]:
    cleaned = text.casefold().replace(",", " ")
    compact = re.sub(r"(?<=\d)\s+(?=\d{3}\b)", "", cleaned)
    numbers = [float(value) for value in re.findall(r"\d+(?:\.\d+)?", compact)]
    if not numbers:
        raise ValueError("lot-area range has no number")
    if re.search(r"\b(?:and\s+up|or\s+more|and\s+above)\b", cleaned) or "+" in cleaned:
        return numbers[0], None
    if len(numbers) < 2:
        raise ValueError("bounded lot-area range requires two values")
    return numbers[0], numbers[1]


def parse_story_height_pair(text: str) -> tuple[int | None, float | None]:
    normalized = text.casefold().replace("′", "'")
    explicit = re.search(
        r"(\d+)\s*stor(?:y|ies)\s*(?:/|\(|,)?\s*(\d+(?:\.\d+)?)\s*(?:feet|foot|ft|')",
        normalized,
    )
    if explicit:
        return int(explicit.group(1)), float(explicit.group(2))
    pair = re.search(r"(?<![\d,])(\d+)\s*/\s*(\d+(?:\.\d+)?)\s*(?:feet|foot|ft|')?", normalized)
    if pair:
        stories, feet = int(pair.group(1)), float(pair.group(2))
        if stories > 200 or feet < stories:
            raise ValueError("story/height pair is implausible")
        return stories, feet
    raise ValueError("story/height pair could not be parsed")


def _row_parts(line: str) -> tuple[str, str, str] | None:
    pair_pattern = r"\d+\s*(?:stories?)?\s*(?:/|\()\s*\d+(?:\.\d+)?\s*(?:feet|foot|ft|')?\)?"
    pairs = list(re.finditer(pair_pattern, line, re.IGNORECASE))
    if len(pairs) != 2:
        return None
    return line[: pairs[0].start()].strip(" |:\t"), pairs[0].group(), pairs[1].group()


def parse_height_tier_rows(
    text: str, *, source_id: str, page_start: int, page_end: int | None = None
) -> list[HeightTier]:
    tiers: list[HeightTier] = []
    for line in text.splitlines():
        parts = _row_parts(" ".join(line.split()))
        if not parts:
            continue
        area_text, minimum_text, maximum_text = parts
        try:
            area_min, area_max = parse_lot_area_range(area_text)
            minimum_stories, minimum_height = parse_story_height_pair(minimum_text)
            maximum_stories, maximum_height = parse_story_height_pair(maximum_text)
        except ValueError:
            continue
        normalized = (
            f"Lot Area: {area_min:g} to "
            f"{area_max:g} square feet; " if area_max is not None
            else f"Lot Area: {area_min:g} square feet and above; "
        )
        normalized += (
            f"Minimum Building Height: {minimum_stories} stories / {minimum_height:g} feet; "
            f"Maximum Building Height: {maximum_stories} stories / {maximum_height:g} feet"
        )
        tiers.append(
            HeightTier(
                tier_id=f"tier_{len(tiers)}_{int(area_min)}",
                lot_area_min_sqft=area_min,
                lot_area_max_sqft=area_max,
                minimum_stories=minimum_stories,
                minimum_height_ft=minimum_height,
                maximum_stories=maximum_stories,
                maximum_height_ft=maximum_height,
                source_id=source_id,
                page_start=page_start,
                page_end=page_end,
                raw_excerpt=line.strip(),
                normalized_table_excerpt=normalized,
            )
        )
    if not tiers:
        raise ValueError("no unambiguous height-tier rows found")
    return tiers


def extract_tiered_height_standard(
    text: str,
    *,
    zone_name: str,
    source_id: str,
    page_start: int,
    page_end: int | None = None,
    table_number: str | None = None,
    table_name: str | None = None,
) -> TieredHeightStandard:
    lower = text.casefold()
    transit = bool(re.search(r"(?:light rail|transit).{0,100}(?:station|feet)", lower, re.S))
    distance = None
    distance_match = re.search(r"within\s+([\d,]+)\s*(?:feet|foot|ft)", lower)
    if distance_match:
        distance = float(distance_match.group(1).replace(",", ""))
    source_ids = [source_id]
    return TieredHeightStandard(
        zone_name=zone_name,
        table_name=table_name,
        table_number=table_number,
        applicability_type="transit_proximity" if transit else "standard",
        transit_distance_ft=distance if transit else None,
        transit_system=(
            "Hudson-Bergen Light Rail" if "hudson" in lower and "light rail" in lower else None
        ),
        applies_when_partly_or_wholly_within_distance=(
            transit and "partly or wholly" in lower
        ),
        tiers=parse_height_tier_rows(
            text, source_id=source_id, page_start=page_start, page_end=page_end
        ),
        source_ids=source_ids,
    )


def extract_density_control_rule(
    text: str, *, source_id: str, zone_name: str | None = None
) -> DensityControlRule | None:
    normalized = " ".join(text.split())
    match = re.search(
        r"density\s+is\s+not\s+regulated\s+by\s+floor\s+area\s+ratio\s+or\s+units\s+per\s+acre[^.]*\.",
        normalized,
        re.IGNORECASE,
    )
    if not match:
        return None
    alternative = (
        "building envelope based on site size and shape"
        if re.search(r"building envelope.{0,100}(?:size|shape)", normalized, re.I)
        else None
    )
    return DensityControlRule(
        zone_name=zone_name,
        regulated_by_far=False,
        regulated_by_units_per_acre=False,
        alternative_control_method=alternative,
        finding=match.group().strip(),
        status="verified",
        source_ids=[source_id],
    )


def _tier_for_area(standard: TieredHeightStandard, lot_area_sqft: float) -> HeightTier | None:
    return next(
        (
            tier
            for tier in standard.tiers
            if lot_area_sqft >= tier.lot_area_min_sqft
            and (tier.lot_area_max_sqft is None or lot_area_sqft <= tier.lot_area_max_sqft)
        ),
        None,
    )


def select_tiered_height(
    *,
    lot_area_sqft: float | None,
    transit_proximity_verified: bool | None,
    standard_table: TieredHeightStandard,
    transit_table: TieredHeightStandard | None = None,
) -> HeightSelectionResult:
    sources = list(dict.fromkeys([
        *standard_table.source_ids,
        *(transit_table.source_ids if transit_table else []),
    ]))
    if lot_area_sqft is None:
        return HeightSelectionResult(
            selection_status="not_selectable",
            selection_basis=(
                "The governing plan contains a verified lot-area tier table, but "
                "a parcel-specific tier cannot be selected until lot area is verified."
            ),
            missing_dependencies=["verified lot_area_sqft"],
            source_ids=sources,
            resolution_reason="missing_lot_area",
        )
    standard_tier = _tier_for_area(standard_table, lot_area_sqft)
    transit_tier = _tier_for_area(transit_table, lot_area_sqft) if transit_table else None
    if standard_tier is None:
        return HeightSelectionResult(
            selection_status="not_selectable",
            selection_basis="Verified lot area did not match an extracted standard tier.",
            missing_dependencies=["matching standard tier"],
            source_ids=sources,
            resolution_reason="validation_failed",
        )
    if transit_proximity_verified is True and transit_tier:
        selected, scenario = transit_tier, "transit_proximity"
    elif transit_proximity_verified is False or not transit_table:
        selected, scenario = standard_tier, "standard"
    else:
        return HeightSelectionResult(
            selection_status="multiple_scenarios",
            standard_scenario_tier=standard_tier,
            transit_scenario_tier=transit_tier,
            selection_basis=(
                f"Verified lot area of approximately {lot_area_sqft:g} square feet "
                "selects both documented scenarios; transit proximity remains unverified."
            ),
            missing_dependencies=["verified HBLR transit proximity"],
            source_ids=sources,
            resolution_reason="verified_conditional_scenarios",
        )
    result = HeightSelectionResult(
        selection_status="selected",
        selected_scenario=scenario,
        selected_tier=selected,
        standard_scenario_tier=standard_tier,
        transit_scenario_tier=transit_tier,
        selection_basis=(
            f"Verified lot area of approximately {lot_area_sqft:g} square feet falls "
            f"within the {selected.lot_area_min_sqft:g}–"
            f"{selected.lot_area_max_sqft:g}-square-foot tier."
            if selected.lot_area_max_sqft is not None
            else f"Verified lot area of approximately {lot_area_sqft:g} square feet falls within the open-ended tier."
        ),
        source_ids=sources,
        parcel_application_verified=True,
        resolution_reason="verified_tier_selected",
    )
    LOGGER.info(
        "tiered_height_resolution table=%r zone=%r lot_area_sqft=%r "
        "transit_proximity_status=%r selected_scenario=%r selected_tier_id=%r "
        "maximum_stories=%r maximum_height_ft=%r resolution_reason=%s",
        standard_table.table_number,
        standard_table.zone_name,
        lot_area_sqft,
        transit_proximity_verified,
        scenario,
        selected.tier_id,
        selected.maximum_stories,
        selected.maximum_height_ft,
        result.resolution_reason,
    )
    return result


def validate_height_selection(
    result: HeightSelectionResult,
    *,
    lot_area_sqft: float | None,
    transit_proximity_verified: bool | None,
    standard_table: TieredHeightStandard,
    transit_table: TieredHeightStandard | None = None,
) -> bool:
    rerun = select_tiered_height(
        lot_area_sqft=lot_area_sqft,
        transit_proximity_verified=transit_proximity_verified,
        standard_table=standard_table,
        transit_table=transit_table,
    )
    return rerun == result
