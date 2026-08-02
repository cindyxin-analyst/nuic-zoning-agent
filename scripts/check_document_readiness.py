from __future__ import annotations

import sqlite3
from pathlib import Path

from src.document_resolver import PROJECT_ROOT, load_registry


def main() -> None:
    registry = load_registry()
    index_path = PROJECT_ROOT / "storage" / "indexes" / "zoning_chunks.sqlite3"
    counts: dict[str, int] = {}
    if index_path.exists():
        connection = sqlite3.connect(index_path)
        try:
            counts = dict(connection.execute(
                "SELECT document_id, COUNT(*) FROM zoning_chunks GROUP BY document_id"
            ).fetchall())
        finally:
            connection.close()
    print("Document | Registry | Source | Extracted | Chunked | Indexed | Ready")
    for document_id, document in sorted(registry["documents"].items()):
        extracted = PROJECT_ROOT / "storage" / "extracted" / f"{document_id}.json"
        chunks = PROJECT_ROOT / "storage" / "chunks" / f"{document_id}.jsonl"
        source = document.get("local_path")
        source_exists = bool(source and (PROJECT_ROOT / source).exists())
        ready = extracted.exists() and chunks.exists() and counts.get(document_id, 0) > 0
        print(
            f"{document_id} | {document.get('ingestion_status')} | {source_exists} | "
            f"{extracted.exists()} | {chunks.exists()} | {counts.get(document_id, 0)} | {ready}"
        )


if __name__ == "__main__":
    main()
