from __future__ import annotations

import json

from src.parcel_dimensions import fetch_lot_dimensions


def main() -> None:
    block = "28903"
    lot = "12"

    print("=" * 80)
    print("PARCEL DIMENSIONS CHECK")
    print("=" * 80)
    print(f"Block: {block}")
    print(f"Lot:   {lot}")

    result = fetch_lot_dimensions(
        block=block,
        lot=lot,
    )

    print("\nResult:")
    print(
        json.dumps(
            result,
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()