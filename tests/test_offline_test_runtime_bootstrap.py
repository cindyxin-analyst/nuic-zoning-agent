from __future__ import annotations

import json
from pathlib import Path
import socket
import sqlite3

from scripts.bootstrap_offline_test_runtime import (
    DEMO_FILENAMES, REQUIRED_DOCUMENT_IDS, bootstrap,
)


def test_clean_checkout_bootstrap_is_complete_offline_and_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv("NUIC_ENVIRONMENT", "test")
    monkeypatch.setenv("NUIC_STORAGE_MODE", "local")
    monkeypatch.setenv("NUIC_ENFORCE_KNOWLEDGE_STARTUP", "false")
    monkeypatch.setenv("OPENAI_ENABLED", "false")
    monkeypatch.setenv("ALLOW_REMOTE_DOCUMENT_FETCH", "false")
    monkeypatch.setenv("NUIC_LOCAL_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(socket, "create_connection", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("socket attempted")))
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("DNS attempted")))

    index = tmp_path / "storage" / "indexes" / "zoning_chunks.sqlite3"
    manifest = tmp_path / "runtime" / "manifest.json"
    assert not index.exists() and not manifest.exists()
    first = bootstrap(tmp_path)
    second = bootstrap(tmp_path)
    assert first["input_hash"] == second["input_hash"]
    assert first["index_sha256"] == second["index_sha256"]
    assert set(REQUIRED_DOCUMENT_IDS) <= set(first["indexed_document_ids"])
    assert index.is_file() and manifest.is_file()
    with sqlite3.connect(index) as connection:
        assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert connection.execute("SELECT COUNT(*) FROM zoning_chunks").fetchone()[0] > 0
    registry = json.loads((tmp_path / "data" / "zoning_registry.json").read_text(encoding="utf-8"))
    production = registry["source_manager"]["production_index"]
    assert production["path"] == "storage/indexes/zoning_chunks.sqlite3"
    assert set(REQUIRED_DOCUMENT_IDS) <= set(production["document_ids"])
    fixture_root = Path("tests/fixtures/demo_outputs")
    assert all((fixture_root / name).is_file() for name in DEMO_FILENAMES)

    from src.runtime_context import get_runtime_context
    from src.runtime_environment import clear_runtime_project_root_cache
    clear_runtime_project_root_cache()
    runtime = get_runtime_context()
    assert runtime.hydrated and runtime.manifest_valid
    assert runtime.active_index_path == str(index)
    clear_runtime_project_root_cache()
