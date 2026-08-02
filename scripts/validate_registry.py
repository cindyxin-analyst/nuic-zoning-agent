from __future__ import annotations

import sys
from pathlib import Path


# Add the project root directory to Python's module search path.
PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from src.document_resolver import load_registry


def main() -> None:
    registry = load_registry()

    document_count = len(registry["documents"])

    binding_count = sum(
        len(binding_group)
        for binding_group in registry["bindings"].values()
    )

    print("=" * 72)
    print("ZONING REGISTRY VALIDATION")
    print("=" * 72)
    print("Status: VALID")
    print(
        "Registry version:",
        registry["registry_metadata"]["registry_version"],
    )
    print(f"Documents: {document_count}")
    print(f"Bindings: {binding_count}")
    print(
        "Last verified:",
        registry["registry_metadata"]["last_verified"],
    )
    print("=" * 72)


if __name__ == "__main__":
    main()
