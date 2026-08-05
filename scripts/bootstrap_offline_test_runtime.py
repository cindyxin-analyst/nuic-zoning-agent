"""Build the complete deterministic offline zoning runtime used by CI tests."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
DEFAULT_RUNTIME_ROOT = PROJECT_ROOT / ".test-runtime"
REQUIRED_DOCUMENT_IDS = (
    "jersey_city_ldo",
    "jackson_hill_rdp",
    "journal_square_2060_rdp",
)
DEMO_FILENAMES = (
    "285_liberty.json",
    "127_129_warner.json",
    "2859_kennedy.json",
)
BOOTSTRAP_VERSION = 1


class OfflineBootstrapError(RuntimeError):
    pass


def _require_offline_test_environment() -> None:
    if os.environ.get("NUIC_ENVIRONMENT", "test").casefold() != "test":
        raise OfflineBootstrapError("Offline bootstrap requires NUIC_ENVIRONMENT=test")
    if os.environ.get("NUIC_STORAGE_MODE", "local").casefold() != "local":
        raise OfflineBootstrapError("Offline bootstrap requires NUIC_STORAGE_MODE=local")
    forbidden = {
        "OPENAI_ENABLED": "false",
        "ALLOW_REMOTE_DOCUMENT_FETCH": "false",
        "NUIC_ENFORCE_KNOWLEDGE_STARTUP": "false",
    }
    for name, required in forbidden.items():
        configured = os.environ.get(name, required).strip().casefold()
        if configured != required:
            raise OfflineBootstrapError(f"{name} must be {required} for offline bootstrap")
        os.environ[name] = required


def _input_hash(registry_path: Path, chunks: list[Path]) -> str:
    digest = hashlib.sha256()
    digest.update(f"offline-test-runtime-v{BOOTSTRAP_VERSION}".encode())
    digest.update(registry_path.read_bytes())
    for path in chunks:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    for name in DEMO_FILENAMES:
        fixture = PROJECT_ROOT / "tests" / "fixtures" / "demo_outputs" / name
        digest.update(name.encode())
        digest.update(fixture.read_bytes())
    return digest.hexdigest()


def _validate_index(index_path: Path) -> tuple[int, list[str]]:
    connection = sqlite3.connect(index_path)
    try:
        quick_check = connection.execute("PRAGMA quick_check").fetchone()[0]
        if quick_check != "ok":
            raise OfflineBootstrapError(f"SQLite quick_check failed: {quick_check}")
        row_count = int(connection.execute("SELECT COUNT(*) FROM zoning_chunks").fetchone()[0])
        document_ids = sorted(row[0] for row in connection.execute(
            "SELECT DISTINCT document_id FROM zoning_chunks"
        ))
    finally:
        connection.close()
    missing = set(REQUIRED_DOCUMENT_IDS) - set(document_ids)
    if row_count < 1 or missing:
        raise OfflineBootstrapError(
            f"Offline index is incomplete; missing document IDs: {sorted(missing)}"
        )
    return row_count, document_ids


def bootstrap(runtime_root: Path | None = None) -> dict:
    _require_offline_test_environment()
    root = (runtime_root or Path(os.environ.get("NUIC_LOCAL_DATA_DIR", DEFAULT_RUNTIME_ROOT))).resolve()
    chunks = [PROJECT_ROOT / "storage" / "chunks" / f"{item}.jsonl" for item in REQUIRED_DOCUMENT_IDS]
    registry_source = PROJECT_ROOT / "data" / "zoning_registry.json"
    for path in [registry_source, *chunks]:
        if not path.is_file():
            raise OfflineBootstrapError(f"Tracked offline fixture is missing: {path.relative_to(PROJECT_ROOT)}")
    for name in DEMO_FILENAMES:
        path = PROJECT_ROOT / "tests" / "fixtures" / "demo_outputs" / name
        if not path.is_file():
            raise OfflineBootstrapError(f"Tracked demo fixture is missing: {name}")

    signature = _input_hash(registry_source, chunks)
    version = f"offline-test-{signature[:12]}"
    index_relative = "storage/indexes/zoning_chunks.sqlite3"
    index_path = root / index_relative
    registry_path = root / "data" / "zoning_registry.json"
    manifest_path = root / "runtime" / "manifest.json"
    existing = {}
    try:
        existing = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
    if existing.get("input_hash") != signature or not index_path.is_file():
        from src.zoning_retrieval import rebuild_index
        index_path.parent.mkdir(parents=True, exist_ok=True)
        rebuild_index(PROJECT_ROOT / "storage" / "chunks", index_path)

    row_count, indexed_ids = _validate_index(index_path)
    registry = json.loads(registry_source.read_text(encoding="utf-8"))
    registry["source_manager"] = {
        "audit_log": [], "test_indexes": {},
        "production_index": {
            "version": version,
            "document_ids": indexed_ids,
            "activated_at": "offline-test-bootstrap",
            "path": index_relative,
            "sha256": hashlib.sha256(index_path.read_bytes()).hexdigest(),
        },
    }
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    registry_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")
    manifest = {
        "version": version,
        "input_hash": signature,
        "index_sha256": registry["source_manager"]["production_index"]["sha256"],
        "indexed_document_ids": indexed_ids,
        "row_count": row_count,
        "files": [
            {"path": "data/zoning_registry.json"},
            {"path": index_relative},
        ],
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    os.environ["NUIC_LOCAL_DATA_DIR"] = str(root)
    os.environ["NUIC_DEMO_OUTPUT_ROOT"] = str(PROJECT_ROOT / "tests" / "fixtures" / "demo_outputs")
    from src.runtime_environment import clear_runtime_project_root_cache
    clear_runtime_project_root_cache()
    from src.runtime_context import get_runtime_context
    from src.zoning_retrieval import search_chunks
    runtime = get_runtime_context()
    if not runtime.hydrated or not runtime.manifest_valid:
        raise OfflineBootstrapError("RuntimeContext did not hydrate the offline test index")
    for document_id in REQUIRED_DOCUMENT_IDS:
        results = search_chunks(
            "maximum building height", allowed_document_ids=[document_id],
            index_path=index_path,
        )
        if not results:
            raise OfflineBootstrapError(f"Search smoke returned no rows for {document_id}")
    return {**manifest, "runtime_root": str(root), "index_path": str(index_path)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--validate-only", action="store_true")
    parser.parse_args()
    _require_offline_test_environment()
    original_connection = socket.create_connection
    original_getaddrinfo = socket.getaddrinfo
    def blocked(*_args, **_kwargs):
        raise OfflineBootstrapError("Network access is disabled during offline bootstrap")
    socket.create_connection = blocked
    socket.getaddrinfo = blocked
    try:
        result = bootstrap()
    finally:
        socket.create_connection = original_connection
        socket.getaddrinfo = original_getaddrinfo
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
