from __future__ import annotations

import json

from src.document_resolver import (
    resolve_documents_for_zoning_result,
)


def main() -> None:
    zoning_result = {
        "redevelopment_plan": (
            "Jackson Hill Redevelopment Plan"
        ),
        "base_zone": None,
        "overlays": [],
        "zone_name": (
            "Zone 1 - Neighborhood Mixed Use"
        ),
    }

    document_package = (
        resolve_documents_for_zoning_result(
            zoning_result
        )
    )

    print("=" * 72)
    print("PHASE 4 → PHASE 5 DOCUMENT RESOLUTION")
    print("=" * 72)

    print(
        json.dumps(
            document_package,
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()