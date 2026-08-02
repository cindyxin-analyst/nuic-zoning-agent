from __future__ import annotations

import re
import unicodedata


ZONE_IDENTIFIER_PATTERN = re.compile(
    r"\bzone\s+([a-z0-9]+(?:[.\-][a-z0-9]+)*)\b",
    re.IGNORECASE,
)


def normalize_zone_scope(
    value: str | None,
) -> str | None:
    """
    Convert different versions of the same zone heading
    into one stable lookup key.

    Examples:

        "ZONE 1: Neighborhood Mixed Use"
            -> "zone:1"

        "Zone 1 - Neighborhood Mixed Use"
            -> "zone:1"

        "Zone 1 — Neighborhood Mixed Use"
            -> "zone:1"
    """
    if value is None:
        return None

    text = unicodedata.normalize(
        "NFKC",
        str(value),
    ).strip()

    if not text:
        return None

    zone_match = ZONE_IDENTIFIER_PATTERN.search(
        text
    )

    if zone_match:
        zone_identifier = (
            zone_match.group(1).casefold()
        )

        return f"zone:{zone_identifier}"

    # Fallback for nonstandard scopes.
    normalized = text.casefold()

    normalized = re.sub(
        r"[:–—]+",
        "-",
        normalized,
    )

    normalized = re.sub(
        r"\s*-\s*",
        "-",
        normalized,
    )

    normalized = re.sub(
        r"\s+",
        " ",
        normalized,
    )

    return normalized.strip()