from __future__ import annotations

import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from src.zoning_pipeline import run_zoning_pipeline


def main() -> None:
    address = "127-129 Warner Ave, Jersey City, NJ"

    print("=" * 80)
    print("PHASE 1-5 ZONING DOCUMENT PIPELINE")
    print("=" * 80)

    print(f"\nAddress: {address}")

    result = run_zoning_pipeline(address)

    print("\nPROPERTY")
    print("-" * 80)
    print(
        json.dumps(
            result["property"],
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    )

    print("\nPHASE 4 ZONING RESULT")
    print("-" * 80)
    print(
        json.dumps(
            result["zoning_result"],
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    )

    print("\nPHASE 5 DOCUMENT PACKAGE")
    print("-" * 80)
    print(
        json.dumps(
            result["document_package"],
            indent=2,
            ensure_ascii=False,
            default=str,
        )
    )

    primary_document = result[
        "document_package"
    ]["primary_document"]

    print("\nSUMMARY")
    print("-" * 80)
    print(
        "Primary document:",
        primary_document["document_title"],
    )
    print(
        "Primary document ID:",
        primary_document["document_id"],
    )
    print(
        "Supplemental documents:",
        len(
            result["document_package"][
                "supplemental_documents"
            ]
        ),
    )
    print(
        "Amendments:",
        len(
            result["document_package"]["amendments"]
        ),
    )

    print("\nStatus: PASS")
    print("=" * 80)


if __name__ == "__main__":
    main()