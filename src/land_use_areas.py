from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


LandUseAreaApplicability = Literal[
    "applicable", "candidate", "not_applicable", "unknown"
]
LandUseRuleType = Literal[
    "permitted_use", "density", "land_coverage", "building_height",
    "maximum_stories", "setback", "rear_yard", "side_yard", "front_yard",
    "parking", "parking_space_area", "loading", "landscaping", "open_space",
    "minimum_lot_area", "minimum_lot_width", "accessory_use", "sign",
    "screening", "design_review", "other",
]

LAND_USE_AREA_ALIASES = {
    "residential": {
        "residential", "residential area", "residential reuse area",
        "residential re use area",
    },
    "mixed_use": {
        "mixed use", "mixed use area", "mixed use areas",
    },
    "public_quasi_public": {
        "public and quasi public reuse area",
        "public and quasi public re use area",
        "public quasi public reuse area",
        "public quasi public re use area",
        "public and quasi public",
    },
}
AREA_DISPLAY_NAMES = {
    "residential": "Residential",
    "mixed_use": "Mixed Use Areas",
    "public_quasi_public": "Public and Quasi-Public Reuse Area",
}


class DocumentPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    text: str


class LandUseRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_type: LandUseRuleType
    land_use_area: str
    finding: str
    value: float | int | None = None
    secondary_value: float | int | None = None
    unit: str | None = None
    secondary_unit: str | None = None
    ratio_numerator: float | None = None
    ratio_denominator: float | None = None
    ratio_basis: str | None = None
    conditions: list[str] = Field(default_factory=list)
    status: Literal[
        "permitted", "conditional", "prohibited", "unknown", "requires_review"
    ]
    page: int
    end_page: int | None = None
    excerpt: str


class ExtractedLandUseArea(BaseModel):
    model_config = ConfigDict(extra="forbid")

    area_id: str
    area_name: str
    start_page: int
    end_page: int
    text: str
    rules: list[LandUseRule] = Field(default_factory=list)


def normalize_section_heading(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).casefold()
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", " ", text)
    text = text.replace("&", " and ")
    text = re.sub(r"[-–—/]+", " ", text)
    text = re.sub(r"^\s*(?:\d+|[ivxlcdm]+|[a-z])[\s().:-]+", "", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def canonical_land_use_area(value: str | None) -> str | None:
    if not value:
        return None
    normalized = normalize_section_heading(value)
    for area_id, aliases in LAND_USE_AREA_ALIASES.items():
        if normalized in aliases:
            return area_id
        if any(alias in normalized for alias in aliases if len(alias) > 10):
            return area_id
    return None


def resolve_selected_land_use_area(
    area_ids: Iterable[str], *, subdistrict: str | None
) -> tuple[Literal["resolved", "multiple_candidates", "unresolved"], str | None]:
    unique = list(dict.fromkeys(area_ids))
    selected = canonical_land_use_area(subdistrict)
    if selected and selected in unique:
        return "resolved", selected
    if len(unique) == 1 and selected == unique[0]:
        return "resolved", unique[0]
    return ("multiple_candidates" if len(unique) > 1 else "unresolved"), None


def _heading_area(line: str) -> str | None:
    normalized = normalize_section_heading(line)
    for area_id, aliases in LAND_USE_AREA_ALIASES.items():
        if normalized in aliases:
            return area_id
    return None


def _sentences(text: str) -> list[str]:
    return [
        " ".join(item.split())
        for item in re.split(r"(?<=[.;])\s+|\n{2,}", text)
        if item.strip()
    ]


def _number(pattern: str, text: str) -> float | None:
    match = re.search(pattern, text, re.IGNORECASE)
    return float(match.group(1).replace(",", "")) if match else None


def _rules(area_id: str, text: str, page: int, end_page: int) -> list[LandUseRule]:
    rules: list[LandUseRule] = []
    for sentence in _sentences(text):
        low = sentence.casefold()
        rule_type: LandUseRuleType | None = None
        value = secondary = None
        unit = secondary_unit = None
        status: Literal["permitted", "conditional", "prohibited", "unknown", "requires_review"] = "conditional"
        if "permitted use" in low or re.search(r"\bshall be permitted\b", low):
            rule_type, status = "permitted_use", "permitted"
        elif "dwelling units per acre" in low:
            rule_type, value, unit = "density", _number(r"([\d,]+(?:\.\d+)?)\s+dwelling units per acre", sentence), "dwelling units/acre"
        elif "coverage" in low and "%" in low:
            rule_type, value, unit = "land_coverage", _number(r"([\d.]+)\s*%", sentence), "%"
        elif ("height" in low or "stories" in low) and re.search(r"\d", sentence):
            stories = _number(r"([\d.]+)\s+stor(?:y|ies)", sentence)
            feet = _number(r"([\d.]+)\s*(?:feet|foot|ft)", sentence)
            rule_type, value, unit = "building_height", stories or feet, "stories" if stories else "ft"
            secondary, secondary_unit = (feet, "ft") if stories and feet else (None, None)
        elif "setback" in low:
            rule_type, value, unit = "setback", _number(r"([\d.]+)\s*(?:feet|foot|ft)", sentence), "ft"
        elif "rear yard" in low:
            rule_type, value, unit = "rear_yard", _number(r"([\d.]+)\s*(?:feet|foot|ft)", sentence), "ft"
        elif "parking space" in low or "parking" in low:
            rule_type = "parking_space_area" if "square feet" in low and "space" in low else "parking"
            value = _number(r"([\d.]+)\s*(?:square feet|sq\.?\s*ft)", sentence)
            unit = "sq ft" if value is not None else None
        elif "loading" in low and re.search(r"\d", sentence):
            if re.search(r"required\s+(?:no\.?|number).{0,30}\n?\s*\d+\s+\d+", sentence, re.I):
                rule_type, status = "loading", "requires_review"
            else:
                rule_type, value, unit = "loading", _number(r"([\d.]+)\s*(?:feet|foot|ft)", sentence), "ft"
        elif "landscap" in low:
            rule_type, value, unit = "landscaping", _number(r"([\d.]+)\s*%", sentence), "%"
        elif "open space" in low:
            rule_type, value, unit = "open_space", _number(r"([\d.]+)\s*%", sentence), "%"
        elif "minimum lot area" in low:
            rule_type, value, unit = "minimum_lot_area", _number(r"([\d,]+)\s*(?:square feet|sq\.?\s*ft)", sentence), "sq ft"
        elif "sign" in low and re.search(r"\d", sentence):
            rule_type, value, unit = "sign", _number(r"([\d.]+)\s*(?:square feet|sq\.?\s*ft)", sentence), "sq ft"
        elif "screen" in low and re.search(r"\d", sentence):
            rule_type, value, unit = "screening", _number(r"([\d.]+)\s*(?:feet|foot|ft)", sentence), "ft"
        elif "accessory" in low:
            rule_type = "accessory_use"
        if rule_type:
            rules.append(
                LandUseRule(
                    rule_type=rule_type,
                    land_use_area=area_id,
                    finding=sentence,
                    value=value,
                    secondary_value=secondary,
                    unit=unit,
                    secondary_unit=secondary_unit,
                    status=status,
                    page=page,
                    end_page=end_page if end_page != page else None,
                    excerpt=sentence[:1000],
                )
            )
    return rules


def validate_rule_numeric_grounding(rule: LandUseRule) -> bool:
    """Reject extracted/LLM-modified numbers absent from the bounded source excerpt."""
    excerpt_numbers = {
        float(item.replace(",", ""))
        for item in re.findall(r"\d[\d,]*(?:\.\d+)?", rule.excerpt)
    }
    claimed = {
        float(value)
        for value in (
            rule.value,
            rule.secondary_value,
            rule.ratio_numerator,
            rule.ratio_denominator,
        )
        if value is not None
    }
    return claimed <= excerpt_numbers


def validate_land_use_area_consistency(
    *,
    selected_land_use_area: str | None,
    findings: list[Any],
    calculations: dict[str, Any],
) -> list[str]:
    """Return fail-closed diagnostics for cross-area calculation contamination."""
    errors: list[str] = []
    selected = canonical_land_use_area(selected_land_use_area)
    numerical_areas = {
        canonical_land_use_area(getattr(item, "land_use_area", None))
        for item in findings
        if getattr(item, "value", None) is not None
    } - {None}
    if not selected and any(
        getattr(item, "status", None) == "calculated" for item in calculations.values()
    ):
        errors.append("area_specific_calculation_without_selected_land_use_area")
    if selected and numerical_areas - {selected}:
        errors.append("cross_area_standard_contamination")
    return errors


def extract_land_use_areas(pages: list[DocumentPage]) -> list[ExtractedLandUseArea]:
    """Extract complete, possibly cross-page land-use sections by sibling headings."""
    markers: list[tuple[int, int, str]] = []
    page_lines = [page.text.splitlines() for page in pages]
    for page_index, lines in enumerate(page_lines):
        for line_index, line in enumerate(lines):
            area_id = _heading_area(line)
            if area_id:
                markers.append((page_index, line_index, area_id))
    areas: list[ExtractedLandUseArea] = []
    for index, (page_index, line_index, area_id) in enumerate(markers):
        next_marker = markers[index + 1] if index + 1 < len(markers) else None
        pieces: list[str] = []
        page_pieces: list[tuple[int, str]] = []
        end_page_index = len(pages) - 1
        for current in range(page_index, len(pages)):
            start = line_index if current == page_index else 0
            stop = len(page_lines[current])
            if next_marker and current == next_marker[0]:
                stop = next_marker[1]
                end_page_index = current
            piece = "\n".join(page_lines[current][start:stop])
            pieces.append(piece)
            page_pieces.append((pages[current].page_number, piece))
            if next_marker and current == next_marker[0]:
                break
        text = "\n".join(pieces).strip()
        start_page = pages[page_index].page_number
        end_page = pages[end_page_index].page_number
        rules = [
            rule
            for rule_page, piece in page_pieces
            for rule in _rules(area_id, piece, rule_page, rule_page)
            if validate_rule_numeric_grounding(rule)
        ]
        areas.append(
            ExtractedLandUseArea(
                area_id=area_id,
                area_name=AREA_DISPLAY_NAMES[area_id],
                start_page=start_page,
                end_page=end_page,
                text=text,
                rules=rules,
            )
        )
    return areas
