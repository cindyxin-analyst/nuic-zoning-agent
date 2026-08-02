from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable


_ZONE_PREFIX = re.compile(
    r"(?:^|[\s)])(?:[A-Z]\s*[).]\s*)?ZONE\s*([0-9]+[A-Z]?)\s*[:\-–—]?\s*",
    re.IGNORECASE,
)


@dataclass
class ParsedSection:
    heading: str
    zone_id: str
    zone_name: str
    texts: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.texts)


def parse_zone_heading(text: str) -> tuple[str, str, str] | None:
    """Recognize numbered plan zones despite prefixes, OCR spacing and joined body text."""
    normalized = re.sub(r"(?i)Z\s*O\s*N\s*E", "ZONE", text)
    match = _ZONE_PREFIX.search(normalized)
    if not match:
        return None
    tail = normalized[match.end() :].strip()
    uppercase = re.match(r"[A-Z][A-Z0-9 /&'\-]{2,}", tail)
    if uppercase and sum(char.isupper() for char in uppercase.group()) >= 3:
        name = uppercase.group().strip()
    else:
        name = re.split(r"[\n.;]", tail, maxsplit=1)[0].strip()
    if not name:
        return None
    number = match.group(1).casefold()
    name = re.sub(r"\s+", " ", name).strip(" :-–—")
    heading = f"ZONE {match.group(1).upper()}: {name.upper()}"
    return heading, f"zone_{number}", name.title()


class SectionHierarchyParser:
    def parse(self, blocks: Iterable[str]) -> list[ParsedSection]:
        sections: list[ParsedSection] = []
        current: ParsedSection | None = None
        for block in blocks:
            parsed = parse_zone_heading(block)
            if parsed:
                heading, zone_id, zone_name = parsed
                current = ParsedSection(
                    heading=heading, zone_id=zone_id, zone_name=zone_name
                )
                sections.append(current)
            if current is not None:
                current.texts.append(block)
        return sections
