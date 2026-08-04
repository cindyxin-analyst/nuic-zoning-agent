from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any
from src.zoning_scope import (
    normalize_zone_scope,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

CHUNKS_DIR = (
    PROJECT_ROOT
    / "storage"
    / "chunks"
)

DEFAULT_INDEX_PATH = (
    PROJECT_ROOT
    / "storage"
    / "indexes"
    / "zoning_chunks.sqlite3"
)


class ZoningRetrievalError(Exception):
    """Base exception for zoning retrieval errors."""


class ZoningIndexBuildError(ZoningRetrievalError):
    """Raised when the zoning index cannot be built."""


class ZoningIndexSearchError(ZoningRetrievalError):
    """Raised when the zoning index cannot be searched."""


class ZoningIndexBootstrapError(ZoningRetrievalError):
    """Raised when neither a hydrated nor bundled retrieval index is valid."""


STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "be",
    "can",
    "does",
    "for",
    "from",
    "i",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "to",
    "what",
    "which",
    "with",
}


def _resolve_project_path(
    path_value: str | Path | None,
) -> Path:
    """
    Resolve a path relative to the project root.

    Absolute paths are returned unchanged.
    """
    if path_value is not None:
        path = Path(path_value)
        return path if path.is_absolute() else PROJECT_ROOT / path

    from src.runtime_environment import runtime_project_root
    from src.storage_backend import StorageConfig

    runtime_root = runtime_project_root()
    try:
        registry = json.loads(
            (runtime_root / "data" / "zoning_registry.json").read_text(encoding="utf-8")
        )
        current = registry.get("source_manager", {}).get("production_index", {}).get("path")
        runtime_index = runtime_root / str(current) if current else None
        if runtime_index is not None and _valid_nonempty_index(runtime_index):
            return runtime_index
    except (OSError, json.JSONDecodeError):
        pass

    if _valid_nonempty_index(DEFAULT_INDEX_PATH):
        return DEFAULT_INDEX_PATH

    mode = StorageConfig.from_sources().mode
    detail = (
        "Supabase runtime hydration did not provide a valid production index "
        "and the bundled canonical fallback is missing."
        if mode == "supabase"
        else "The bundled canonical zoning index is missing or invalid."
    )
    raise ZoningIndexBootstrapError(
        f"No validated zoning retrieval index is available. {detail}"
    )


def _valid_nonempty_index(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size == 0:
        return False
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        row = connection.execute("SELECT COUNT(*) FROM zoning_chunks").fetchone()
        return bool(row and int(row[0]) > 0)
    except sqlite3.Error:
        return False
    finally:
        if connection is not None:
            connection.close()


def _prepare_fts_query(query: str) -> str:
    """
    Convert a natural-language query into an SQLite FTS5 query.

    Example:
        "What is the maximum building height?"
        ->
        '"maximum" OR "building" OR "height"'
    """
    tokens = re.findall(
        r"[A-Za-z0-9]+",
        query.casefold(),
    )

    useful_tokens = [
        token
        for token in tokens
        if token not in STOP_WORDS
        and len(token) > 1
    ]

    # Remove duplicates while preserving order.
    useful_tokens = list(
        dict.fromkeys(useful_tokens)
    )

    if not useful_tokens:
        raise ZoningRetrievalError(
            "The retrieval query contains no usable search terms."
        )

    return " OR ".join(
        f'"{token}"'
        for token in useful_tokens
    )


def _load_chunk_line(
    line: str,
    chunk_path: Path,
    line_number: int,
) -> dict[str, Any]:
    """
    Parse and validate one JSONL chunk record.
    """
    try:
        chunk = json.loads(line)
    except json.JSONDecodeError as exc:
        raise ZoningIndexBuildError(
            f"Invalid JSON in {chunk_path}, "
            f"line {line_number}: {exc}"
        ) from exc

    if not isinstance(chunk, dict):
        raise ZoningIndexBuildError(
            f"Chunk in {chunk_path}, line {line_number} "
            "must be a JSON object."
        )

    required_fields = {
        "chunk_id",
        "document_id",
        "text",
    }

    missing_fields = required_fields - chunk.keys()

    if missing_fields:
        raise ZoningIndexBuildError(
            f"Chunk in {chunk_path}, line {line_number} "
            f"is missing required fields: "
            f"{sorted(missing_fields)}"
        )

    if not str(chunk["text"]).strip():
        raise ZoningIndexBuildError(
            f"Chunk '{chunk['chunk_id']}' in {chunk_path} "
            "contains empty text."
        )

    return chunk


def rebuild_index(
    chunks_directory: str | Path | None = None,
    index_path: str | Path | None = None,
) -> Path:
    """
    Rebuild the SQLite FTS index from all JSONL chunk files.

    Each non-empty JSONL line represents one zoning chunk.
    """
    chunks_directory = Path(chunks_directory) if chunks_directory is not None else CHUNKS_DIR

    index_path = Path(index_path) if index_path is not None else DEFAULT_INDEX_PATH

    if not chunks_directory.is_absolute():
        chunks_directory = (
            PROJECT_ROOT
            / chunks_directory
        )

    if not index_path.is_absolute():
        index_path = (
            PROJECT_ROOT
            / index_path
        )

    if not chunks_directory.exists():
        raise ZoningRetrievalError(
            "Chunks directory does not exist: "
            f"{chunks_directory}"
        )

    chunk_paths = sorted(
        chunks_directory.glob("*.jsonl")
    )

    if not chunk_paths:
        raise ZoningRetrievalError(
            "No JSONL chunk files were found in: "
            f"{chunks_directory}"
        )

    index_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    connection = sqlite3.connect(
        index_path
    )

    chunk_count = 0

    try:
        connection.execute(
            "DROP TABLE IF EXISTS zoning_chunks"
        )

        connection.execute(
            """
            CREATE VIRTUAL TABLE zoning_chunks
            USING fts5(
                chunk_id UNINDEXED,
                document_id UNINDEXED,
                document_title UNINDEXED,
                section,
                section_id UNINDEXED,
                zone_scope UNINDEXED,
                zone_scope_key UNINDEXED,
                page_start UNINDEXED,
                page_end UNINDEXED,
                effective_date UNINDEXED,
                source_type UNINDEXED,
                text,
                metadata_json UNINDEXED,
                tokenize = 'porter unicode61'
            )
            """
        )

        for chunk_path in chunk_paths:
            with chunk_path.open(
                "r",
                encoding="utf-8",
            ) as file:
                for line_number, line in enumerate(
                    file,
                    start=1,
                ):
                    if not line.strip():
                        continue

                    try:
                        chunk = json.loads(
                            line
                        )
                    except json.JSONDecodeError as exc:
                        raise ZoningRetrievalError(
                            "Invalid JSON in chunk file "
                            f"'{chunk_path}' at line "
                            f"{line_number}: {exc}"
                        ) from exc

                    required_fields = {
                        "chunk_id",
                        "document_id",
                        "text",
                    }

                    missing_fields = (
                        required_fields
                        - chunk.keys()
                    )

                    if missing_fields:
                        raise ZoningRetrievalError(
                            "Chunk file "
                            f"'{chunk_path}' line "
                            f"{line_number} is missing "
                            f"required fields: "
                            f"{sorted(missing_fields)}"
                        )

                    connection.execute(
                        """
                        INSERT INTO zoning_chunks (
                            chunk_id,
                            document_id,
                            document_title,
                            section,
                            section_id,
                            zone_scope,
                            zone_scope_key,
                            page_start,
                            page_end,
                            effective_date,
                            source_type,
                            text,
                            metadata_json
                        )
                        VALUES (
                            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                        )
                        """,
                        (
                            chunk["chunk_id"],
                            chunk["document_id"],
                            chunk.get(
                                "document"
                            ),
                            chunk.get(
                                "section"
                            ),
                            chunk.get("section_id"),
                            chunk.get(
                                "zone_scope"
                            ),
                            chunk.get(
                                "zone_scope_key"
                            ),
                            chunk.get(
                                "page_start",
                                chunk.get("page"),
                            ),
                            chunk.get(
                                "page_end",
                                chunk.get("page"),
                            ),
                            chunk.get(
                                "effective_date"
                            ),
                            chunk.get(
                                "source"
                            ),
                            chunk.get(
                                "text",
                                "",
                            ),
                            json.dumps(
                                chunk,
                                ensure_ascii=False,
                            ),
                        ),
                    )

                    chunk_count += 1

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

    if chunk_count == 0:
        raise ZoningRetrievalError(
            "No valid chunks were inserted into "
            "the zoning index."
        )

    return index_path


def search_chunks(
    query: str,
    *,
    allowed_document_ids: list[str],
    top_k: int = 10,
    zone_name: str | None = None,
    allowed_section_ids: list[str] | None = None,
    index_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """
    Search indexed zoning chunks.

    When zone_name is provided, only return:

    1. Chunks belonging to the requested zone.
    2. Global chunks that have no zone scope.

    Chunks belonging to a different zone are excluded.

    Parameters
    ----------
    query:
        Search text used by SQLite FTS5.

    allowed_document_ids:
        Document IDs that are allowed to participate
        in the search.

    top_k:
        Maximum number of candidate chunks to return.

    zone_name:
        Optional zoning subdistrict name, such as
        "Zone 1 - Neighborhood Mixed Use".

    index_path:
        Path to the SQLite zoning index.
    """
    if not allowed_document_ids:
        return []

    if top_k <= 0:
        return []

    index_path = _resolve_project_path(index_path)

    if not index_path.exists():
        raise ZoningRetrievalError(
            "Index does not exist: "
            f"{index_path}"
        )

    fts_query = _prepare_fts_query(
        query
    )

    placeholders = ",".join(
        "?"
        for _ in allowed_document_ids
    )

    normalized_zone = normalize_zone_scope(
        zone_name
    )

    section_clause = ""
    section_parameters: list[Any] = []
    if allowed_section_ids:
        section_placeholders = ",".join("?" for _ in allowed_section_ids)
        section_clause = f" AND section_id IN ({section_placeholders})"
        section_parameters = list(allowed_section_ids)

    if normalized_zone:
        sql = f"""
            SELECT
                metadata_json,
                bm25(zoning_chunks)
                    AS retrieval_score
            FROM zoning_chunks
            WHERE zoning_chunks MATCH ?
              AND document_id
                  IN ({placeholders})
              {section_clause}
              AND (
                    zone_scope_key = ?
                    OR zone_scope_key = ''
                    OR zone_scope_key IS NULL
              )
            ORDER BY
                CASE
                    WHEN zone_scope_key = ?
                    THEN 0
                    ELSE 1
                END,
                retrieval_score
            LIMIT ?
        """

        parameters: list[Any] = [
            fts_query,
            *allowed_document_ids,
            *section_parameters,
            normalized_zone,
            normalized_zone,
            top_k,
        ]

    else:
        sql = f"""
            SELECT
                metadata_json,
                bm25(zoning_chunks)
                    AS retrieval_score
            FROM zoning_chunks
            WHERE zoning_chunks MATCH ?
              AND document_id
                  IN ({placeholders})
              {section_clause}
            ORDER BY retrieval_score
            LIMIT ?
        """

        parameters = [
            fts_query,
            *allowed_document_ids,
            *section_parameters,
            top_k,
        ]

    connection = sqlite3.connect(
        index_path
    )

    connection.row_factory = (
        sqlite3.Row
    )

    try:
        rows = connection.execute(
            sql,
            parameters,
        ).fetchall()

    except sqlite3.Error as exc:
        raise ZoningRetrievalError(
            "Unable to search the zoning index: "
            f"{exc}"
        ) from exc

    finally:
        connection.close()

    results: list[dict[str, Any]] = []

    for row in rows:
        try:
            result = json.loads(
                row["metadata_json"]
            )

        except (
            json.JSONDecodeError,
            TypeError,
        ) as exc:
            raise ZoningRetrievalError(
                "The zoning index contains invalid "
                "chunk metadata JSON."
            ) from exc

        result["retrieval_score"] = float(
            row["retrieval_score"]
        )

        result_scope_key = result.get(
            "zone_scope_key"
        )

        result["zone_match"] = bool(
            normalized_zone
            and result_scope_key
            == normalized_zone
        )

        results.append(result)

    from src.evidence_guardrails import validate_retrieved_chunks

    validate_retrieved_chunks(results, allowed_document_ids=allowed_document_ids)
    return results

def get_index_statistics(
    index_path: str | Path | None = None,
) -> dict[str, Any]:
    """
    Return basic statistics about the current zoning index.

    Useful for validation scripts and debugging.
    """
    resolved_index_path = _resolve_project_path(
        index_path
    )

    if not resolved_index_path.exists():
        raise ZoningIndexSearchError(
            "Zoning index does not exist: "
            f"{resolved_index_path}"
        )

    connection: sqlite3.Connection | None = None

    try:
        connection = sqlite3.connect(
            resolved_index_path
        )

        total_chunks = connection.execute(
            """
            SELECT COUNT(*)
            FROM zoning_chunks
            """
        ).fetchone()[0]

        total_documents = connection.execute(
            """
            SELECT COUNT(
                DISTINCT document_id
            )
            FROM zoning_chunks
            """
        ).fetchone()[0]

        document_rows = connection.execute(
            """
            SELECT
                document_id,
                COUNT(*) AS chunk_count
            FROM zoning_chunks
            GROUP BY document_id
            ORDER BY document_id
            """
        ).fetchall()

    except sqlite3.Error as exc:
        raise ZoningIndexSearchError(
            "Failed to read zoning index "
            f"statistics: {exc}"
        ) from exc

    finally:
        if connection is not None:
            connection.close()

    return {
        "index_path": str(
            resolved_index_path
        ),
        "total_chunks": int(total_chunks),
        "total_documents": int(
            total_documents
        ),
        "documents": [
            {
                "document_id": row[0],
                "chunk_count": int(row[1]),
            }
            for row in document_rows
        ],
    }
