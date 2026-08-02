from __future__ import annotations

from typing import Any


DEVELOPMENT_STANDARD_QUERIES = {
    "permitted_uses": (
        "permitted uses", "principal permitted uses", "uses permitted",
        "land use provisions", "residential uses", "commercial uses",
    ),
    "lot_coverage": (
        "land coverage", "lot coverage", "building coverage", "maximum coverage",
    ),
    "front_setback": ("front setback", "front yard", "setback from street line"),
    "rear_setback": ("rear setback", "rear yard"),
    "side_setback": ("side setback", "side yard"),
    "parking": ("off-street parking", "parking requirement", "parking spaces"),
    "minimum_lot_area": ("minimum lot area", "lot size", "minimum site area"),
    "minimum_lot_width": ("minimum lot width", "lot frontage"),
    "open_space": ("open space", "landscaping", "recreation area"),
    "building_type": (
        "building type", "townhouse", "multiple dwelling", "mixed use building",
    ),
    "density_height": (
        "density and height", "floor area ratio", "units per acre",
        "graduated density table", "maximum height", "maximum stories",
    ),
}


def retrieve_development_standard_sections(
    sections: list[dict[str, Any]], *, neighbor_count: int = 1
) -> dict[str, list[dict[str, Any]]]:
    """Scan the complete controlling document by topic and expand neighboring sections."""
    result: dict[str, list[dict[str, Any]]] = {}
    for topic, phrases in DEVELOPMENT_STANDARD_QUERIES.items():
        indexes = {
            index
            for index, section in enumerate(sections)
            if any(
                phrase in (
                    f"{section.get('heading', '')} {section.get('text', '')}"
                ).casefold()
                for phrase in phrases
            )
        }
        expanded = {
            neighbor
            for index in indexes
            for neighbor in range(
                max(0, index - neighbor_count),
                min(len(sections), index + neighbor_count + 1),
            )
        }
        result[topic] = [sections[index] for index in sorted(expanded)]
    return result
