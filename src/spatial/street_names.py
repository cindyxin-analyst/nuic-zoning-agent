from __future__ import annotations

import re
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal


class StreetNameMatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    input_name: str
    normalized_name: str
    matched_name: str | None = None
    status: Literal["exact", "alias", "ambiguous", "not_found"]
    candidate_names: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


_SUFFIXES = {
    "avenue": "ave", "street": "st", "road": "rd", "drive": "dr",
    "boulevard": "blvd", "highway": "hwy", "place": "pl", "lane": "ln",
}
_ALIASES = {
    "john f kennedy blvd": "kennedy blvd",
    "j f kennedy blvd": "kennedy blvd",
    "jfk blvd": "kennedy blvd",
}


def normalize_street_name(value: str | None) -> str:
    text = re.sub(r"[^a-z0-9 ]+", " ", (value or "").casefold())
    tokens = [_SUFFIXES.get(token, token) for token in text.split()]
    normalized = " ".join(tokens)
    normalized = re.sub(r"\b(\d+)(st|nd|rd|th)\b", r"\1", normalized)
    return _ALIASES.get(normalized, normalized)


def match_street_name(value: str, candidates: list[str]) -> StreetNameMatch:
    normalized = normalize_street_name(value)
    matches = [item for item in candidates if normalize_street_name(item) == normalized]
    if len(matches) == 1:
        status = "exact" if value.casefold().strip() == matches[0].casefold().strip() else "alias"
        return StreetNameMatch(input_name=value, normalized_name=normalized, matched_name=matches[0], status=status, candidate_names=matches)
    if len(matches) > 1:
        return StreetNameMatch(input_name=value, normalized_name=normalized, status="ambiguous", candidate_names=matches, warnings=["Multiple official street features share this normalized name."])
    return StreetNameMatch(input_name=value, normalized_name=normalized, status="not_found")
