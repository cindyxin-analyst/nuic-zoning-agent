"""Offline production startup smoke for a pre-ingested temporary runtime."""

from __future__ import annotations

import os

from src.api import create_app
from src.knowledge_runtime import enforce_knowledge_startup


def main() -> int:
    if os.environ.get("NUIC_ENVIRONMENT", "").casefold() != "production":
        raise RuntimeError("Smoke requires NUIC_ENVIRONMENT=production")
    if os.environ.get("NUIC_STORAGE_MODE", "").casefold() != "local":
        raise RuntimeError("Smoke requires NUIC_STORAGE_MODE=local")
    enforce_knowledge_startup()
    create_app(enforce_knowledge_runtime=True)
    print("Offline production knowledge startup smoke passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
