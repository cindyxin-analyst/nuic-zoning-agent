from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from src.document_resolver import load_registry
from src.zoning_retrieval import DEFAULT_INDEX_PATH

ROOT = Path(__file__).resolve().parents[1]


def audit_index(index_path: str | Path = DEFAULT_INDEX_PATH) -> dict[str, Any]:
    registry = load_registry()
    known = set(registry["documents"])
    connection = sqlite3.connect(Path(index_path))
    try:
        rows = connection.execute("SELECT metadata_json FROM zoning_chunks").fetchall()
    finally:
        connection.close()
    chunks: list[dict[str, Any]] = []
    invalid_metadata = 0
    for (raw,) in rows:
        try:
            value = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            invalid_metadata += 1
            continue
        chunks.append(value)
    ids = [str(item.get("chunk_id") or "") for item in chunks]
    documents = [item.get("document_id") for item in chunks]
    missing = sum("document_id" not in item for item in chunks)
    empty = sum(item.get("document_id") in ("", None) for item in chunks)
    unknown = sorted({str(item) for item in documents if item not in (None, "") and item not in known})
    duplicates = sorted(key for key, count in Counter(ids).items() if key and count > 1)
    by_document: dict[str, dict[str, int | bool]] = defaultdict(lambda: {
        "chunk_count": 0, "missing_section_count": 0, "missing_page_count": 0,
        "re_ingestion_required": False,
    })
    for item in chunks:
        key = str(item.get("document_id") or "<missing>")
        row = by_document[key]
        row["chunk_count"] = int(row["chunk_count"]) + 1
        if not item.get("section_id"):
            row["missing_section_count"] = int(row["missing_section_count"]) + 1
        if item.get("page") is None and item.get("page_start") is None:
            row["missing_page_count"] = int(row["missing_page_count"]) + 1
        row["re_ingestion_required"] = key == "<missing>" or key not in known
    unsafe = bool(missing or empty or unknown or duplicates or invalid_metadata)
    return {
        "audit_passed": not unsafe,
        "total_chunks": len(rows),
        "canonical_document_id_chunks": sum(item in known for item in documents),
        "chunks_missing_document_id": missing,
        "chunks_empty_document_id": empty,
        "unknown_document_ids": unknown,
        "duplicate_chunk_ids": duplicates,
        "invalid_metadata_rows": invalid_metadata,
        "chunks_missing_section_metadata": sum(not item.get("section_id") for item in chunks),
        "chunks_missing_page_metadata": sum(item.get("page") is None and item.get("page_start") is None for item in chunks),
        "documents_requiring_re_ingestion": sorted(key for key, value in by_document.items() if value["re_ingestion_required"]),
        "documents": dict(sorted(by_document.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", default=str(DEFAULT_INDEX_PATH))
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--output")
    args = parser.parse_args()
    report = audit_index(args.index)
    rendered = json.dumps(report, indent=2)
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)
    (artifacts / "phase17_5_index_audit.json").write_text(rendered, encoding="utf-8")
    text_report = "\n".join(f"{key}: {value}" for key, value in report.items() if key != "documents")
    (artifacts / "phase17_5_index_audit.txt").write_text(text_report, encoding="utf-8")
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    print(rendered if args.json else text_report)
    raise SystemExit(0 if report["audit_passed"] else 1)


if __name__ == "__main__":
    main()
