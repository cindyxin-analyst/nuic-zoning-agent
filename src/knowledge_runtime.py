from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
from typing import Any

import pymupdf

from src.external_sources.document_loader import load_registered_document
from src.external_sources.registry import get_registered_knowledge_source
from src.pdf_ingestion import extract_pdf
from src.section_chunker import chunk_extracted_document
from src.settings import Settings, get_settings
from src.zoning_retrieval import rebuild_index, search_chunks


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOCUMENT_ID = "jersey_city_residential_property_guide"
PARSER_VERSION = "pymupdf-layout-v1"
EXTRACTION_SCHEMA_VERSION = "phase23.5-v1"
CHUNKING_VERSION = "section-chunker-v1"
GUIDE_TOPICS = {
    "additional dwelling unit", "residential density", "adu", "aho",
    "garage conversion", "historic rehabilitation", "townhouse subdivision",
    "accessory dwelling unit", "affordable housing overlay",
}


class KnowledgeRuntimeError(RuntimeError): pass


def _rooted(path: Path) -> Path:
    return path if path.is_absolute() else PROJECT_ROOT / path


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    temporary.replace(path)


def _structured_rules() -> dict[str, Any]:
    common = {
        "source_document_id": DOCUMENT_ID,
        "authority_level": "official_administrative_guidance",
        "valid_as_of": "2026-07-29",
        "rule_status": "guidance_requires_currency_check",
    }
    density = {
        "R-1": {"1800": 2, "2000": 2, "2400": 2, "2500": 2, "2560": 3, "3000": 3, "4000": 4, "5000": 5},
        "R-2": {"1800": 2, "2000": 3, "2400": 3, "2500": 3, "2560": 3, "3000": 4, "4000": 5, "5000": 6},
        "R-3": {"fixed_units": 4}, "RH-1": {"fixed_units": 2},
        "RH-2": {"1800": 2, "2000": 2, "2400": 2, "2500": 2, "2560": 3, "3000": 3, "4000": 4, "5000": 5},
        "RC-1": {"1800": 3, "2000": 3, "2400": 4, "2500": 4, "2560": 4, "3000": 5, "4000": 6, "5000": 8},
        "RC-2": {"1800": 3, "2000": 3, "2400": 4, "2500": 4, "2560": 4, "3000": 5, "4000": 7, "5000": 9},
        "RC-3": {"1800": 3, "2000": 4, "2400": 4, "2500": 5, "2560": 5, "3000": 6, "4000": 7, "5000": 9},
    }
    adu = {
        "R-1": {"max_height_ft": 18, "max_stories": 2, "side_setback_ft": 2, "rear_setback_ft": 2, "parking": "exempt"},
        "R-2": {"max_height_ft": 18, "max_stories": 2, "side_setback_ft": 3, "rear_setback_ft": 3, "max_lot_coverage_pct": 80, "parking": "R-2 minimum"},
        "RH-1": {"max_height_ft": 18, "side_setback_ft": 2, "rear_setback_ft": 0, "max_lot_coverage_pct": 75, "max_building_coverage_pct": 55, "parking": "exempt"},
        "RH-2": {"max_height_ft": 18, "max_stories": 2, "side_setback_ft": 2, "rear_setback_ft": 0, "max_lot_coverage_pct": 75, "parking": "exempt"},
    }
    return {
        "density_reference": {**common, "source_page": 5, "source_section": "Density Reference Table",
                              "source_excerpt": "The number of dwelling units permitted depends on zone and lot size.", "by_zone": density},
        "aho": {**common, "source_page": 7, "source_section": "Affordable Housing Overlay",
                "source_excerpt": "10%, 15%, or 20% set-aside; fractional contribution uses $180,000.",
                "applicability": "residential permitted use", "conditional_zones": ["RH-1", "RH-2"],
                "set_aside_rates": {"low_moderate_middle_income": 0.10, "upper_income": 0.15, "tax_credit_or_bond": 0.20},
                "fractional_contribution_per_unit": 180000},
        "adu": {**common, "source_page": [8, 9], "source_section": "Standards for ADUs By Zone",
                "source_excerpt": "ADUs are allowed in RH-1, RH-2, R-1, and R-2.", "by_zone": adu,
                "detached_required": True, "additional_adus": 1},
        "garage_conversion": {**common, "source_page": 10, "source_section": "Attached/Ground Floor Garage Conversion",
                              "source_excerpt": "If the property is in R-1, conversion requires conditional use approval.",
                              "allowed_zones": ["R-1"], "conditional_use": True, "maximum_principal_units": 3},
        "historic_rehabilitation": {**common, "source_page": 11, "source_section": "Historically Significant Building",
                                    "source_excerpt": "Historic significance must be determined by the Historic Preservation Office.",
                                    "allowed_zones": ["R-1"], "agency_confirmation_required": True,
                                    "density_du_ac": 75, "minimum_units": 4},
        "townhouse_subdivision": {**common, "source_page": 12, "source_section": "Townhouse Lot Subdivision",
                                  "source_excerpt": "R-1 lots must be at least 5,000 square feet and 50 feet wide.",
                                  "allowed_zones": ["R-1"], "minimum_parent_area_sqft": 5000,
                                  "minimum_parent_width_ft": 50, "minimum_new_lot_area_sqft": 1000,
                                  "minimum_new_lot_width_ft": 18},
        "zoning_determination_letter": {**common, "source_page": 13, "source_section": "Need More Information?",
                                        "source_excerpt": "Apply for a Zoning Determination Letter for an official response."},
    }


def _visual_validation(document: pymupdf.Document) -> dict[str, Any]:
    expectations = {4: "HOUSING GUIDE FLOW CHART", 5: "DENSITY REFERENCE TABLE",
                    8: "Standards for ADUs", 9: "Standards for ADUs", 12: "TOWNHOUSE LOT"}
    checks = []
    for page_number, expected in expectations.items():
        page = document[page_number - 1]
        text = page.get_text("text")
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(1, 1), alpha=False)
        checks.append({
            "page": page_number, "field": "visual_heading",
            "expected": expected, "extracted_value": expected if expected.casefold() in text.casefold() else None,
            "render_width": pixmap.width, "render_height": pixmap.height,
            "status": "passed" if expected.casefold() in text.casefold() and pixmap.width > 0 else "manual_review",
        })
    return {"checks": checks, "status": "passed" if all(c["status"] == "passed" for c in checks) else "failed"}


def _artifact_current(manifest_path: Path, content_hash: str) -> bool:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        required = ["pages.json", "chunks.json", "structured_rules.json", "validation_report.json"]
        hashes = manifest.get("artifact_hashes", {})
        return (
            manifest["content_hash"] == content_hash
            and manifest["parser_version"] == PARSER_VERSION
            and manifest["extraction_schema_version"] == EXTRACTION_SCHEMA_VERSION
            and manifest["chunking_version"] == CHUNKING_VERSION
            and all((manifest_path.parent / name).is_file() for name in required)
            and all(
                sha256((manifest_path.parent / name).read_bytes()).hexdigest() == hashes.get(name)
                for name in required
            )
            and manifest["validation_status"] == "passed"
        )
    except (OSError, KeyError, json.JSONDecodeError):
        return False


def ingest_regulatory_document(document_id: str, *, force: bool = False,
                               settings: Settings | None = None) -> dict[str, Any]:
    if document_id != DOCUMENT_ID:
        raise KeyError(f"Unsupported registered knowledge document: {document_id}")
    settings = settings or get_settings()
    loaded = load_registered_document(document_id, settings=settings)
    artifact_dir = _rooted(settings.knowledge_artifact_dir) / document_id
    manifest_path = artifact_dir / "manifest.json"
    if not force and _artifact_current(manifest_path, loaded.content_hash):
        return {"status": "skipped", "message": "Knowledge artifacts are current. Ingestion skipped.",
                "manifest": json.loads(manifest_path.read_text(encoding="utf-8"))}

    source = get_registered_knowledge_source(document_id)
    extracted_path = extract_pdf(document_id=document_id, document={
        "document_title": source.title, "document_type": source.source_type,
        "effective_date": str(source.valid_as_of) if source.valid_as_of else None,
        # Persist the registry representation, never the resolved runtime path.
        "source_type": "official", "local_path": str(source.local_path),
    }, pdf_path=loaded.internal_path, output_path=artifact_dir / "_extracted.json")
    extracted = json.loads(extracted_path.read_text(encoding="utf-8"))
    extracted["local_path"] = str(source.local_path)
    extracted_path.write_text(
        json.dumps(extracted, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    knowledge_chunks_path = artifact_dir / "_chunks.jsonl"
    chunks = chunk_extracted_document(extracted_path, output_path=knowledge_chunks_path)
    pdf = pymupdf.open(loaded.internal_path)
    try:
        visual = _visual_validation(pdf)
        page_count = len(pdf)
    finally:
        pdf.close()
    rules = _structured_rules()
    validation = {
        "validation_status": visual["status"], "visual_content": visual,
        "structured_rule_count": len(rules),
        "verified_rules_generated": visual["status"] == "passed",
    }
    _write_json(artifact_dir / "pages.json", extracted["pages"])
    _write_json(artifact_dir / "chunks.json", chunks)
    _write_json(artifact_dir / "structured_rules.json", rules if visual["status"] == "passed" else {})
    _write_json(artifact_dir / "validation_report.json", validation)
    indexed_at = datetime.now(timezone.utc).isoformat()
    _write_json(artifact_dir / "ingestion_log.json", {
        "document_id": document_id, "status": "completed", "indexed_at": indexed_at,
        "network_used": False, "parser": PARSER_VERSION,
    })
    index_dir = _rooted(settings.knowledge_index_dir)
    chunk_source = index_dir / "chunks"
    chunk_source.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(knowledge_chunks_path, chunk_source / f"{document_id}.jsonl")
    index_path = rebuild_index(chunk_source, index_dir / "zoning_chunks.sqlite3")
    artifact_names = ["pages.json", "chunks.json", "structured_rules.json", "validation_report.json"]
    manifest = {
        "document_id": document_id, "content_hash": loaded.content_hash,
        "page_count": page_count, "parser_version": PARSER_VERSION,
        "extraction_schema_version": EXTRACTION_SCHEMA_VERSION,
        "chunking_version": CHUNKING_VERSION, "indexed_at": indexed_at,
        "validation_status": visual["status"], "index_file": index_path.name,
        "artifact_hashes": {
            name: sha256((artifact_dir / name).read_bytes()).hexdigest()
            for name in artifact_names
        },
    }
    _write_json(manifest_path, manifest)
    knowledge_chunks_path.unlink(missing_ok=True)
    return {"status": "ingested", "message": "Knowledge artifacts created.", "manifest": manifest}


def classify_guide_topic(question: str) -> bool:
    normalized = question.casefold()
    return any(topic in normalized for topic in GUIDE_TOPICS)


def resolve_knowledge_document_ids(
    question: str, zoning_context: dict[str, Any] | None,
) -> list[str]:
    """Add guidance only for relevant residential questions and contexts."""
    if not classify_guide_topic(question):
        return []
    context = zoning_context or {}
    base_zone = str(context.get("base_zone") or "").upper()
    plan = context.get("redevelopment_plan")
    residential_zones = {"R-1", "R-2", "R-3", "RH-1", "RH-2", "RC-1", "RC-2", "RC-3"}
    if plan or (base_zone and base_zone not in residential_zones):
        return []
    return [DOCUMENT_ID]


def retrieve_guide_knowledge(question: str, *, applicable_document_ids: list[str],
                             settings: Settings | None = None) -> dict[str, Any]:
    if not classify_guide_topic(question) or DOCUMENT_ID not in applicable_document_ids:
        return {"chunks": [], "structured_rules": {}}
    settings = settings or get_settings()
    artifact_dir = _rooted(settings.knowledge_artifact_dir) / DOCUMENT_ID
    index_path = _rooted(settings.knowledge_index_dir) / "zoning_chunks.sqlite3"
    report = json.loads((artifact_dir / "validation_report.json").read_text(encoding="utf-8"))
    if report.get("validation_status") != "passed":
        raise KnowledgeRuntimeError("Requires Review: knowledge artifact validation failed.")
    chunks = search_chunks(question, allowed_document_ids=[DOCUMENT_ID], index_path=index_path)
    rules = json.loads((artifact_dir / "structured_rules.json").read_text(encoding="utf-8"))
    return {"chunks": chunks, "structured_rules": rules}


def verify_knowledge_runtime(settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    source = get_registered_knowledge_source(DOCUMENT_ID)
    artifact_dir = _rooted(settings.knowledge_artifact_dir) / DOCUMENT_ID
    index_path = _rooted(settings.knowledge_index_dir) / "zoning_chunks.sqlite3"
    manifest_path = artifact_dir / "manifest.json"
    source_available = bool(source.local_path and (_rooted(Path(source.local_path))).is_file())
    artifact_ok = False
    manifest: dict[str, Any] = {}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        artifact_ok = _artifact_current(manifest_path, manifest["content_hash"])
        with sqlite3.connect(index_path) as connection:
            indexed = connection.execute(
                "SELECT COUNT(*) FROM zoning_chunks WHERE document_id=?", (DOCUMENT_ID,)
            ).fetchone()[0] > 0
    except (OSError, KeyError, json.JSONDecodeError, sqlite3.Error):
        indexed = False
    ready = source_available and artifact_ok and indexed
    status = "healthy" if ready else "unavailable" if settings.require_knowledge_index_on_startup else "degraded"
    result = {
        "status": status, "registry_status": "available", "artifact_status": "ready" if artifact_ok else "missing_or_invalid",
        "index_status": "ready" if indexed else "missing", "document_readiness": "ready" if ready else "requires_review",
        "page_count": manifest.get("page_count"), "indexed_at": manifest.get("indexed_at"),
        "content_hash": (manifest.get("content_hash") or "")[:12] or None,
    }
    if status == "unavailable":
        result["administrator_action"] = (
            f"Run: python -m scripts.ingest_regulatory_document {DOCUMENT_ID}"
        )
    return result


def enforce_knowledge_startup(settings: Settings | None = None) -> dict[str, Any]:
    result = verify_knowledge_runtime(settings)
    if result["status"] == "unavailable":
        raise KnowledgeRuntimeError(result["administrator_action"])
    return result
