from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts.migrate_local_sources_to_supabase import (
    MigrationError,
    _load_cli_environment,
    _require_supabase_config,
    _storage_diagnostics,
    build_plan,
    publish_plan,
    verify_remote,
)
from src.document_resolver import DEFAULT_REGISTRY_PATH, load_registry
from src.storage_backend import RUNTIME_MANIFEST
from tests.test_storage_backend import MemorySupabase


SUPABASE_ENV_KEYS = (
    "NUIC_STORAGE_MODE", "SUPABASE_URL", "SUPABASE_SECRET_KEY", "SUPABASE_BUCKET",
)


def test_cli_loads_supabase_configuration_from_working_directory_env(tmp_path, monkeypatch):
    for key in SUPABASE_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    (tmp_path / ".env").write_text(
        "NUIC_STORAGE_MODE=supabase\n"
        "SUPABASE_URL=https://temporary.example.supabase.co\n"
        "SUPABASE_SECRET_KEY=temporary-test-secret\n"
        "SUPABASE_BUCKET=temporary-bucket\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    _load_cli_environment()
    diagnostics = _storage_diagnostics()
    assert diagnostics == {
        "storage_mode": "supabase", "url_configured": True,
        "secret_configured": True, "bucket_name": "temporary-bucket",
    }


def test_explicit_environment_takes_priority_over_dotenv(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        "NUIC_STORAGE_MODE=local\nSUPABASE_BUCKET=dotenv-bucket\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("NUIC_STORAGE_MODE", "supabase")
    monkeypatch.setenv("SUPABASE_BUCKET", "explicit-bucket")
    monkeypatch.chdir(tmp_path)
    _load_cli_environment()
    diagnostics = _storage_diagnostics()
    assert diagnostics["storage_mode"] == "supabase"
    assert diagnostics["bucket_name"] == "explicit-bucket"


def test_missing_mode_and_secret_report_safe_specific_errors(monkeypatch, capsys):
    monkeypatch.setenv("NUIC_STORAGE_MODE", "local")
    monkeypatch.setenv("SUPABASE_URL", "https://configured.example.supabase.co")
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)
    with pytest.raises(MigrationError) as error:
        _require_supabase_config()
    assert "actual mode: local" in str(error.value)
    assert "SUPABASE_SECRET_KEY is missing" in str(error.value)
    output = capsys.readouterr().out
    assert "secret_configured: False" in output
    assert "https://configured.example.supabase.co" not in output


def test_secret_value_is_never_printed(monkeypatch, capsys):
    secret = "do-not-print-this-test-secret"
    monkeypatch.setenv("NUIC_STORAGE_MODE", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://configured.example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", secret)
    monkeypatch.setenv("SUPABASE_BUCKET", "private")
    config = _require_supabase_config()
    assert config.mode == "supabase"
    captured = capsys.readouterr()
    assert secret not in captured.out and secret not in captured.err


def test_dotenv_load_precedes_project_configuration_imports():
    source = Path("scripts/migrate_local_sources_to_supabase.py").read_text(encoding="utf-8")
    assert source.index("_load_cli_environment()") < source.index("from src.storage_backend import")


def _chunk(source_id: str) -> str:
    return json.dumps({
        "chunk_id": f"{source_id}:1", "document_id": source_id,
        "document_title": source_id, "section": "Rules", "page_start": 1,
        "page_end": 1, "text": "zoning rule with verified source lineage",
    }) + "\n"


def _source(tmp_path: Path, source_id: str, content_hash: str, updated_at: str) -> dict:
    original = tmp_path / "originals" / f"{source_id}.pdf"
    extracted = tmp_path / "manager" / "artifacts" / source_id / "extracted.json"
    chunks = extracted.parent / "chunks"
    original.parent.mkdir(parents=True, exist_ok=True)
    chunks.mkdir(parents=True, exist_ok=True)
    original.write_bytes(("pdf-" + content_hash).encode())
    extracted.write_text(json.dumps({"document_id": source_id}), encoding="utf-8")
    (chunks / f"{source_id}.jsonl").write_text(_chunk(source_id), encoding="utf-8")
    template = deepcopy(load_registry(DEFAULT_REGISTRY_PATH)["documents"]["jersey_city_ldo"])
    template.update({
        "document_id": source_id, "document_title": source_id,
        "upload_id": f"upload-{source_id}", "uploader_session_id": "test",
        "content_hash": content_hash, "current_content_hash": content_hash,
        "updated_at": updated_at, "activation_status": "Active", "status": "active",
        "local_path": str(original),
        "processing_result": {"extracted_path": str(extracted), "chunks_path": str(chunks)},
    })
    return template


def _registry(tmp_path: Path, sources: list[dict]) -> Path:
    registry = load_registry(DEFAULT_REGISTRY_PATH)
    registry["documents"].update({item["document_id"]: item for item in sources})
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(registry), encoding="utf-8")
    return path


def test_registry_path_deduplicates_hash_and_builds_complete_index(tmp_path):
    older = _source(tmp_path, "duplicate_old", "same-hash", "2026-01-01T00:00:00Z")
    newer = _source(tmp_path, "duplicate_new", "same-hash", "2026-02-01T00:00:00Z")
    unique = _source(tmp_path, "unique_source", "unique-hash", "2026-01-01T00:00:00Z")
    plan = build_plan(
        registry_path=_registry(tmp_path, [older, newer, unique]),
        source_manager_root=tmp_path / "manager",
    )
    try:
        assert [item["document_id"] for item in plan.sources] == ["duplicate_new", "unique_source"]
        assert len(plan.duplicates) == 1
        assert plan.object_count >= 11
        assert any(item["path"].endswith("zoning_chunks.sqlite3") for item in plan.runtime_manifest["files"])
    finally:
        import shutil
        shutil.rmtree(plan.staging_root, ignore_errors=True)


def test_missing_registry_and_incomplete_artifacts_fail_closed(tmp_path):
    with pytest.raises(MigrationError, match="does not exist"):
        build_plan(registry_path=tmp_path / "missing.json", source_manager_root=tmp_path)
    source = _source(tmp_path, "incomplete", "hash", "2026-01-01T00:00:00Z")
    Path(source["local_path"]).unlink()
    with pytest.raises(MigrationError, match="incomplete artifact lineage"):
        build_plan(registry_path=_registry(tmp_path, [source]), source_manager_root=tmp_path / "manager")


def test_recovery_from_source_manager_metadata(tmp_path):
    source = _source(tmp_path, "recovered", "recover-hash", "2026-01-01T00:00:00Z")
    metadata = tmp_path / "manager" / "migration_metadata" / "recovered" / "metadata.json"
    metadata.parent.mkdir(parents=True)
    metadata.write_text(json.dumps(source), encoding="utf-8")
    plan = build_plan(source_manager_root=tmp_path / "manager", recover_local_runtime=True)
    try:
        assert [item["document_id"] for item in plan.sources] == ["recovered"]
    finally:
        import shutil
        shutil.rmtree(plan.staging_root, ignore_errors=True)


class RecordingSupabase(MemorySupabase):
    def __init__(self):
        super().__init__()
        self.writes = []
        self.artifacts = []
    def write_bytes(self, object_path, data, content_type=None, overwrite=False):
        self.writes.append(object_path)
        super().write_bytes(object_path, data, content_type, overwrite)
    def save_artifact(self, artifact):
        self.artifacts.append(dict(artifact))


def test_two_phase_publish_activates_manifest_last_and_is_idempotent(tmp_path):
    source = _source(tmp_path, "publish_source", "publish-hash", "2026-01-01T00:00:00Z")
    plan = build_plan(registry_path=_registry(tmp_path, [source]), source_manager_root=tmp_path / "manager")
    backend = RecordingSupabase()
    backend.objects["runtime/files/legacy.json"] = b"legacy"
    backend.objects[RUNTIME_MANIFEST] = json.dumps({
        "version": "incomplete-old", "files": [
            {"path": "legacy.json", "sha256": "wrong", "size": 6}
        ],
    }).encode()
    try:
        publish_plan(plan, backend)
        assert backend.writes[-1] == RUNTIME_MANIFEST
        assert backend.artifacts
        assert backend.objects["runtime/files/legacy.json"] == b"legacy"
        first = dict(backend.objects)
        publish_plan(plan, backend)
        assert backend.objects == first
    finally:
        import shutil
        shutil.rmtree(plan.staging_root, ignore_errors=True)


def test_remote_verify_detects_missing_production_sqlite():
    backend = RecordingSupabase()
    backend.objects[RUNTIME_MANIFEST] = json.dumps({
        "version": "incomplete", "files": [{
            "path": "storage/source_manager/production_indexes/incomplete/zoning_chunks.sqlite3",
            "object_path": "runtime/versions/incomplete/zoning_chunks.sqlite3",
            "sha256": "0" * 64, "size": 10,
        }],
    }).encode()
    report = verify_remote(backend)
    assert report["missing_object_count"] == 1
    assert report["production_index_object_exists"] is False
    assert report["production_index_hydration_test"] is False


def test_upload_failure_does_not_activate_manifest(tmp_path):
    source = _source(tmp_path, "failed_source", "failed-hash", "2026-01-01T00:00:00Z")
    plan = build_plan(registry_path=_registry(tmp_path, [source]), source_manager_root=tmp_path / "manager")

    class Failing(RecordingSupabase):
        def write_bytes(self, object_path, data, content_type=None, overwrite=False):
            if str(object_path).endswith("zoning_chunks.sqlite3"):
                raise RuntimeError("upload failed")
            super().write_bytes(object_path, data, content_type, overwrite)

    backend = Failing()
    try:
        with pytest.raises(RuntimeError, match="upload failed"):
            publish_plan(plan, backend)
        assert RUNTIME_MANIFEST not in backend.objects
    finally:
        import shutil
        shutil.rmtree(plan.staging_root, ignore_errors=True)
