from __future__ import annotations

import json
import sqlite3

from src.planning_precedents.repository import (
    DEFAULT_PRECEDENT_INDEX,
    initialize_precedent_index,
)


def planning_precedent_index_status() -> dict:
    path = initialize_precedent_index(DEFAULT_PRECEDENT_INDEX)
    with sqlite3.connect(path) as connection:
        case_count = connection.execute(
            "SELECT COUNT(*) FROM planning_precedent_cases"
        ).fetchone()[0]
        validated_count = connection.execute(
            "SELECT COUNT(*) FROM planning_precedent_cases "
            "WHERE extraction_status IN ('Validated','Partially Validated')"
        ).fetchone()[0]
        last_indexed = connection.execute(
            "SELECT MAX(indexed_at) FROM planning_precedent_cases"
        ).fetchone()[0]
    return {
        "index_exists": True,
        "case_count": case_count,
        "validated_case_count": validated_count,
        "last_indexed_time": last_indexed,
        "status": "Ready" if validated_count else "Configured But Empty",
    }


def main() -> None:
    print(json.dumps(planning_precedent_index_status(), indent=2))


if __name__ == "__main__":
    main()
