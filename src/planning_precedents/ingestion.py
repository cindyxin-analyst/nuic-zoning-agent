from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import uuid
from typing import Any

from src.planning_precedents.discovery import (
    PlanningResourceLimitError, discover_case_documents,
)
from src.planning_precedents.extraction import extract_precedent_case
from src.planning_precedents.repository import (
    DEFAULT_PRECEDENT_INDEX, upsert_precedent_case,
)
from src.settings import Settings, get_settings


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PARSER_VERSION = "existing-pdf-html-pipeline-v1"
SCHEMA_VERSION = "phase25-v1"
CHUNKING_VERSION = "existing-section-chunker-v1"
EXTRACTION_VERSION = "deterministic-precedent-v1"


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    temporary.replace(path)


def ingest_planning_application(
    application_record: dict[str, Any], *, raw_documents: list[dict[str, Any]] | None = None,
    settings: Settings | None = None, index_path=DEFAULT_PRECEDENT_INDEX,
) -> dict[str, Any]:
    settings = settings or get_settings()
    if not application_record.get("case_id"): raise ValueError("case_id is required")
    raw_documents = raw_documents if raw_documents is not None else application_record.get("documents", [])
    if len(raw_documents) > settings.max_documents_per_case:
        raise PlanningResourceLimitError("Maximum documents per case exceeded.")
    documents = discover_case_documents({**application_record, "documents": raw_documents}, settings=settings)
    case = extract_precedent_case(application_record, documents, raw_documents)
    artifact_root = settings.knowledge_artifact_dir
    if not artifact_root.is_absolute(): artifact_root = PROJECT_ROOT / artifact_root
    root = artifact_root / "planning_precedents" / case.case_id
    source_ids = sorted(set(application_record.get("source_ids", [application_record.get("source_id", "unknown")])))
    document_hashes = {
        doc.document_id: doc.content_hash or sha256(doc.model_dump_json().encode()).hexdigest()
        for doc in documents
    }
    _write(root / "case_metadata.json", application_record)
    _write(root / "documents.json", [item.model_dump(mode="json") for item in documents])
    chunks = [{"case_id": case.case_id, "document_id": raw.get("document_id"),
               "page": item.get("page"), "text": item.get("text", "")}
              for raw in raw_documents for item in raw.get("chunks", [])]
    _write(root / "chunks.json", chunks)
    _write(root / "structured_case.json", case.model_dump(mode="json"))
    _write(root / "validation_report.json", {
        "validation_status": case.extraction_status,
        "warnings": case.validation_warnings,
        "conflicts": [item.model_dump(mode="json") for item in case.conflicts],
    })
    run_id = str(uuid.uuid4())
    total_bytes = sum(int(item.get("size_bytes") or 0) for item in raw_documents)
    audit = {
        "run_id": run_id, "case_id": case.case_id, "source_id": source_ids,
        "documents_discovered": len(raw_documents), "documents_loaded": len(documents),
        "bytes_loaded": total_bytes, "documents_failed": len(raw_documents) - len(documents),
        "validation_status": case.extraction_status, "index_status": "pending",
    }
    upsert_precedent_case(case, index_path)
    audit["index_status"] = "indexed"
    _write(root / "ingestion_log.json", audit)
    manifest = {
        "case_id": case.case_id, "case_number": case.case_number,
        "source_ids": source_ids, "document_content_hashes": document_hashes,
        "parser_version": PARSER_VERSION, "schema_version": SCHEMA_VERSION,
        "chunking_version": CHUNKING_VERSION, "extraction_version": EXTRACTION_VERSION,
        "indexed_at": datetime.now(timezone.utc).isoformat(),
        "validation_status": case.extraction_status,
    }
    _write(root / "manifest.json", manifest)
    return {"case": case, "manifest": manifest, "artifact_dir": root}
