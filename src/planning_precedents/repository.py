from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from src.schemas.planning_precedent import PrecedentCase


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PRECEDENT_INDEX = PROJECT_ROOT / "storage" / "indexes" / "planning_precedents.sqlite3"


class PrecedentIndexError(RuntimeError): pass


def initialize_precedent_index(path: str | Path = DEFAULT_PRECEDENT_INDEX) -> Path:
    resolved = Path(path)
    if not resolved.is_absolute(): resolved = PROJECT_ROOT / resolved
    resolved.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(resolved) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS planning_precedent_cases (
          case_id TEXT PRIMARY KEY, case_number TEXT, municipality TEXT, address TEXT,
          block TEXT, lots_json TEXT, board_type TEXT, application_type TEXT,
          zoning_district TEXT, redevelopment_plan TEXT, final_decision_status TEXT,
          decision_date TEXT, lot_area_sqft REAL, lot_width_ft REAL, lot_depth_ft REAL,
          proposed_units INTEGER, proposed_stories REAL, proposed_height_ft REAL,
          latitude REAL, longitude REAL, extraction_status TEXT, superseded INTEGER,
          indexed_at TEXT, case_json TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS planning_precedent_chunks USING fts5(
          case_id UNINDEXED, case_number UNINDEXED, text
        );
        CREATE TABLE IF NOT EXISTS planning_precedent_documents (
          document_id TEXT PRIMARY KEY, case_id TEXT, document_type TEXT,
          authority_role TEXT, content_hash TEXT, document_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS planning_precedent_relief (
          case_id TEXT, relief_kind TEXT, relief_type TEXT, relief_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS planning_precedent_conditions (
          case_id TEXT, category TEXT, condition_text TEXT, condition_json TEXT NOT NULL
        );
        """)
    return resolved


def upsert_precedent_case(case: PrecedentCase, path: str | Path = DEFAULT_PRECEDENT_INDEX) -> None:
    resolved = initialize_precedent_index(path)
    payload = case.model_dump(mode="json")
    text = " ".join(filter(None, [
        case.case_number, case.address, case.board_type, case.application_type,
        case.zoning_district, case.redevelopment_plan, " ".join(case.proposed_use),
        " ".join(item.relief_type for item in [*case.requested_variances, *case.requested_deviations, *case.requested_waivers]),
        case.final_decision,
    ]))
    with sqlite3.connect(resolved) as db:
        db.execute("""INSERT OR REPLACE INTO planning_precedent_cases VALUES
          (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            case.case_id, case.case_number, case.municipality, case.address, case.block,
            json.dumps(case.lots), case.board_type, case.application_type,
            case.zoning_district, case.redevelopment_plan, case.final_decision_status,
            str(case.decision_date) if case.decision_date else None, case.lot_area_sqft,
            case.lot_width_ft, case.lot_depth_ft, case.proposed_units, case.proposed_stories,
            case.proposed_height_ft, case.latitude, case.longitude, case.extraction_status,
            int(case.superseded), case.indexed_at.isoformat() if case.indexed_at else datetime.now(timezone.utc).isoformat(),
            json.dumps(payload), 
        ))
        db.execute("DELETE FROM planning_precedent_chunks WHERE case_id=?", (case.case_id,))
        db.execute("INSERT INTO planning_precedent_chunks(case_id,case_number,text) VALUES(?,?,?)",
                   (case.case_id, case.case_number, text))
        db.execute("DELETE FROM planning_precedent_documents WHERE case_id=?", (case.case_id,))
        for doc in case.source_documents:
            db.execute("INSERT OR REPLACE INTO planning_precedent_documents VALUES(?,?,?,?,?,?)",
                       (doc.document_id, case.case_id, doc.document_type, doc.authority_role,
                        doc.content_hash, doc.model_dump_json()))
        db.execute("DELETE FROM planning_precedent_relief WHERE case_id=?", (case.case_id,))
        for kind, items in (("variance", case.requested_variances), ("deviation", case.requested_deviations),
                            ("waiver", case.requested_waivers)):
            for item in items:
                db.execute("INSERT INTO planning_precedent_relief VALUES(?,?,?,?)",
                           (case.case_id, kind, item.relief_type, item.model_dump_json()))
        db.execute("DELETE FROM planning_precedent_conditions WHERE case_id=?", (case.case_id,))
        for item in case.approval_conditions:
            db.execute("INSERT INTO planning_precedent_conditions VALUES(?,?,?,?)",
                       (case.case_id, item.condition_category, item.condition_text, item.model_dump_json()))


def load_precedent_cases(path: str | Path = DEFAULT_PRECEDENT_INDEX, *,
                         filters: dict[str, Any] | None = None,
                         include_unverified: bool = False) -> list[PrecedentCase]:
    resolved = initialize_precedent_index(path)
    clauses = ["superseded=0", "municipality='Jersey City'"]
    values: list[Any] = []
    if not include_unverified:
        clauses.extend(["final_decision_status LIKE 'Verified %'", "extraction_status IN ('Validated','Partially Validated')"])
    allowed = {"case_number", "board_type", "application_type", "zoning_district", "redevelopment_plan", "block"}
    for key, value in (filters or {}).items():
        if key not in allowed: raise PrecedentIndexError("Unsupported structured filter.")
        clauses.append(f"{key}=?"); values.append(value)
    with sqlite3.connect(resolved) as db:
        rows = db.execute(
            f"SELECT case_json FROM planning_precedent_cases WHERE {' AND '.join(clauses)} ORDER BY decision_date DESC, case_id",
            values,
        ).fetchall()
    return [PrecedentCase.model_validate_json(row[0]) for row in rows]


def search_precedent_fts(query: str, path: str | Path = DEFAULT_PRECEDENT_INDEX,
                         limit: int = 20) -> list[str]:
    resolved = initialize_precedent_index(path)
    with sqlite3.connect(resolved) as db:
        return [row[0] for row in db.execute(
            "SELECT case_id FROM planning_precedent_chunks WHERE planning_precedent_chunks MATCH ? ORDER BY bm25(planning_precedent_chunks), case_id LIMIT ?",
            (query, limit),
        ).fetchall()]
