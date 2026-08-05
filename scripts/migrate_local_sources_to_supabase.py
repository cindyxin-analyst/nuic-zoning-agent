"""Recover and publish a complete Source Manager runtime (dry-run by default)."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _load_cli_environment() -> None:
    """Load local CLI configuration without overriding explicit environment values."""
    working_env = Path.cwd() / ".env"
    project_env = ROOT / ".env"
    if working_env.is_file():
        load_dotenv(working_env, override=False)
    if project_env != working_env and project_env.is_file():
        load_dotenv(project_env, override=False)


_load_cli_environment()

from src.document_resolver import DEFAULT_REGISTRY_PATH, load_registry, validate_registry
from src.storage_backend import RUNTIME_MANIFEST, StorageConfig, SupabaseStorageBackend, source_object_path
from src.zoning_retrieval import rebuild_index


class MigrationError(RuntimeError):
    pass


def _storage_diagnostics() -> dict[str, Any]:
    mode = str(os.environ.get("NUIC_STORAGE_MODE", "local")).strip().casefold()
    url = str(os.environ.get("SUPABASE_URL", "")).strip()
    secret = str(os.environ.get("SUPABASE_SECRET_KEY", "")).strip()
    bucket = str(os.environ.get("SUPABASE_BUCKET", "nuic-agent-data")).strip()
    return {
        "storage_mode": mode,
        "url_configured": bool(url),
        "secret_configured": bool(secret),
        "bucket_name": bucket,
    }


def _require_supabase_config() -> StorageConfig:
    diagnostics = _storage_diagnostics()
    _print_report(diagnostics)
    errors = []
    if diagnostics["storage_mode"] != "supabase":
        errors.append(
            f"NUIC_STORAGE_MODE must be supabase; actual mode: {diagnostics['storage_mode']}"
        )
    if not diagnostics["url_configured"]:
        errors.append("SUPABASE_URL is missing")
    if not diagnostics["secret_configured"]:
        errors.append("SUPABASE_SECRET_KEY is missing")
    if not diagnostics["bucket_name"]:
        errors.append("SUPABASE_BUCKET is missing")
    if errors:
        raise MigrationError("; ".join(errors))
    return StorageConfig.from_sources()


@dataclass
class MigrationPlan:
    sources: list[dict[str, Any]]
    duplicates: list[dict[str, str]]
    source_files: dict[str, list[tuple[str, Path, str]]]
    runtime_version: str
    staging_root: Path
    runtime_manifest: dict[str, Any]
    registry_path: Path

    @property
    def object_count(self) -> int:
        artifacts = sum(len(items) + 1 for items in self.source_files.values())
        return artifacts + len(self.runtime_manifest["files"]) + 1


def _digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _managed_sources(registry: dict[str, Any], selected: set[str]) -> list[dict[str, Any]]:
    output = []
    for source_id, raw in registry.get("documents", {}).items():
        if selected and source_id not in selected:
            continue
        if not (raw.get("upload_id") or raw.get("uploader_session_id")):
            continue
        item = dict(raw)
        item.setdefault("document_id", source_id)
        output.append(item)
    return output


def _source_hash(source: dict[str, Any]) -> str:
    value = source.get("current_content_hash") or source.get("content_hash") or source.get("file_hash")
    if not value:
        raise MigrationError(f"Source {source.get('document_id')} has no verifiable content hash.")
    return str(value)


def _timestamp(source: dict[str, Any]) -> str:
    return str(source.get("updated_at") or source.get("activated_at") or source.get("created_at") or "")


def _resolve(root: Path, value: str | None) -> Path | None:
    if not value:
        return None
    path = Path(value)
    return path if path.is_absolute() else root / path


def _artifact_files(source: dict[str, Any], project_root: Path, manager_root: Path) -> list[tuple[str, Path, str]]:
    source_id = str(source["document_id"])
    output: list[tuple[str, Path, str]] = []
    original = _resolve(project_root, source.get("local_path") or source.get("stored_file_path"))
    artifact_root = manager_root / "artifacts" / source_id
    extracted = _resolve(project_root, (source.get("processing_result") or {}).get("extracted_path"))
    if extracted is None or not extracted.is_file():
        extracted = artifact_root / "extracted.json"
    chunks = _resolve(project_root, (source.get("processing_result") or {}).get("chunks_path"))
    if chunks is None or not chunks.is_dir():
        chunks = artifact_root / "chunks"
    missing = []
    if original is None or not original.is_file(): missing.append("original")
    if not extracted.is_file(): missing.append("extracted")
    chunk_files = sorted(chunks.glob("*.jsonl")) if chunks.is_dir() else []
    if not chunk_files: missing.append("chunks")
    if missing:
        raise MigrationError(f"Source {source_id} has incomplete artifact lineage: {', '.join(missing)}.")
    output.append((source_object_path(source_id, "original", original.name), original, "original"))
    output.append((source_object_path(source_id, "extracted", "extracted.json"), extracted, "extracted"))
    output.extend((source_object_path(source_id, "chunks", path.name), path, "chunks") for path in chunk_files)
    return output


def _deduplicate(
    sources: list[dict[str, Any]], project_root: Path, manager_root: Path
) -> tuple[list[dict[str, Any]], list[dict[str, str]], dict[str, list[tuple[str, Path, str]]]]:
    candidates: dict[str, list[tuple[dict[str, Any], list[tuple[str, Path, str]]]]] = {}
    for source in sources:
        files = _artifact_files(source, project_root, manager_root)
        candidates.setdefault(_source_hash(source), []).append((source, files))
    selected: list[dict[str, Any]] = []
    duplicates: list[dict[str, str]] = []
    selected_files: dict[str, list[tuple[str, Path, str]]] = {}
    for content_hash, rows in sorted(candidates.items()):
        rows.sort(key=lambda item: (len(item[1]), _timestamp(item[0]), item[0]["document_id"]), reverse=True)
        winner, files = rows[0]
        selected.append(winner)
        selected_files[winner["document_id"]] = files
        duplicates.extend({"content_hash": content_hash, "kept": winner["document_id"], "excluded": item[0]["document_id"]} for item in rows[1:])
    return sorted(selected, key=lambda item: item["document_id"]), duplicates, selected_files


def _discover_registry(explicit: Path | None) -> Path:
    if explicit:
        if not explicit.is_file():
            raise MigrationError(f"Registry backup does not exist: {explicit}")
        return explicit
    candidates = sorted((ROOT / "data" / "backups").glob("zoning_registry.*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    candidates.append(DEFAULT_REGISTRY_PATH)
    for candidate in candidates:
        try:
            if _managed_sources(load_registry(candidate), set()):
                return candidate
        except Exception:
            continue
    raise MigrationError("No registry containing verifiable managed Source metadata was found.")


def _recover_sources_from_root(manager_root: Path, selected: set[str]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    candidates = list((manager_root / "migration_metadata").glob("*/metadata.json"))
    candidates.extend((manager_root / "staging").glob("*/metadata.json"))
    for path in sorted(candidates):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise MigrationError(f"Invalid recovery metadata: {path}") from exc
        source_id = str(record.get("document_id") or record.get("source_id") or "")
        if not source_id or source_id != path.parent.name:
            raise MigrationError(f"Recovery metadata source_id does not match its directory: {path}")
        if selected and source_id not in selected:
            continue
        record["document_id"] = source_id
        _source_hash(record)
        records.append(record)
    if not records:
        raise MigrationError(
            "Source Manager artifacts do not contain complete recovery metadata; "
            "provide --registry-path instead."
        )
    return records


def _clean_registry(sources: list[dict[str, Any]], version: str, index_relative: str) -> dict[str, Any]:
    bundled = load_registry(DEFAULT_REGISTRY_PATH)
    bundled.pop("source_manager", None)
    bundled["documents"] = {
        key: value for key, value in bundled["documents"].items()
        if not value.get("upload_id") and not value.get("uploader_session_id") and value.get("storage_mode") != "local_staging"
    }
    for source in sources:
        bundled["documents"][source["document_id"]] = dict(source)
    bundled["source_manager"] = {
        "audit_log": [],
        "test_indexes": {},
        "production_index": {
            "version": version,
            "document_ids": [item["document_id"] for item in sources],
            "activated_at": datetime.now(timezone.utc).isoformat(),
            "path": index_relative,
        },
    }
    validate_registry(bundled)
    return bundled


def _validate_index(path: Path, expected_ids: set[str]) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        raise MigrationError("Production index was not created or is empty.")
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
        if "zoning_chunks" not in tables:
            raise MigrationError("Production index is missing zoning_chunks FTS.")
        count = int(connection.execute("SELECT COUNT(*) FROM zoning_chunks").fetchone()[0])
        if count < 1:
            raise MigrationError("Production index contains no chunks.")
        indexed = {row[0] for row in connection.execute("SELECT DISTINCT document_id FROM zoning_chunks")}
        missing = expected_ids - indexed
        if missing:
            raise MigrationError(f"Production index is missing expected documents: {sorted(missing)}")
        connection.execute("SELECT document_id, section, page_start, text FROM zoning_chunks WHERE zoning_chunks MATCH 'zoning' LIMIT 1").fetchall()
    finally:
        connection.close()


def build_plan(
    *, registry_path: Path | None = None, source_manager_root: Path | None = None,
    production_index_version: str | None = None, selected_ids: set[str] | None = None,
    recover_local_runtime: bool = False,
) -> MigrationPlan:
    manager_root = (source_manager_root or ROOT / "storage" / "source_manager").resolve()
    if not manager_root.is_dir():
        raise MigrationError(f"Source Manager root does not exist: {manager_root}")
    selected = selected_ids or set()
    if recover_local_runtime:
        source_records = _recover_sources_from_root(manager_root, selected)
        recovered_registry = Path("<source-manager-metadata>")
    else:
        recovered_registry = _discover_registry(registry_path)
        source_records = _managed_sources(load_registry(recovered_registry), selected)
    sources, duplicates, files = _deduplicate(
        source_records, ROOT, manager_root
    )
    if not sources:
        raise MigrationError("No complete, verifiable managed Sources were selected.")
    signature = json.dumps([(_source_hash(item), item["document_id"]) for item in sources], separators=(",", ":"))
    requested = production_index_version or ""
    version = f"runtime-{sha256((signature + requested).encode()).hexdigest()[:12]}"
    staging = Path(tempfile.mkdtemp(prefix="nuic-supabase-migration-"))
    chunks_dir = staging / "chunks"
    chunks_dir.mkdir(parents=True)
    for path in sorted((ROOT / "storage" / "chunks").glob("*.jsonl")):
        shutil.copy2(path, chunks_dir / path.name)
    for source in sources:
        for _, path, artifact_type in files[source["document_id"]]:
            if artifact_type == "chunks":
                shutil.copy2(path, chunks_dir / f"{source['document_id']}-{path.name}")
    index_relative = f"storage/source_manager/production_indexes/{version}/zoning_chunks.sqlite3"
    index = staging / index_relative
    rebuild_index(chunks_dir, index)
    canonical_ids = {"jersey_city_ldo", "jackson_hill_rdp", "journal_square_2060_rdp"}
    _validate_index(index, canonical_ids | {item["document_id"] for item in sources})
    clean = _clean_registry(sources, version, index_relative)
    registry_target = staging / "data" / "zoning_registry.json"
    registry_target.parent.mkdir(parents=True)
    registry_target.write_text(json.dumps(clean, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    runtime_files = []
    for local_path, logical_path in ((index, index_relative), (registry_target, "data/zoning_registry.json")):
        runtime_files.append({
            "path": logical_path,
            "object_path": f"runtime/versions/{version}/{logical_path}",
            "sha256": _digest(local_path), "size": local_path.stat().st_size,
        })
    manifest = {"manifest_schema_version": 2, "revision": 1, "runtime_version": version,
                "updated_at": datetime.now(timezone.utc).isoformat(), "files": runtime_files}
    return MigrationPlan(sources, duplicates, files, version, staging, manifest, recovered_registry)


def _write_verified(backend: SupabaseStorageBackend, object_path: str, data: bytes, content_type: str) -> None:
    backend.write_bytes(object_path, data, content_type, overwrite=True)
    if not backend.exists(object_path) or sha256(backend.read_bytes(object_path)).digest() != sha256(data).digest():
        raise MigrationError(f"Remote object verification failed: {object_path}")


def publish_plan(plan: MigrationPlan, backend: SupabaseStorageBackend) -> None:
    backend.initialize()
    artifact_rows = []
    for source in plan.sources:
        source_id = source["document_id"]
        for object_path, local_path, artifact_type in plan.source_files[source_id]:
            data = local_path.read_bytes()
            _write_verified(backend, object_path, data, "application/octet-stream")
            artifact_rows.append({"source_id": source_id, "artifact_type": artifact_type, "object_path": object_path, "content_hash": sha256(data).hexdigest(), "size_bytes": len(data), "updated_at": datetime.now(timezone.utc).isoformat()})
        metadata = json.dumps(source, ensure_ascii=False, separators=(",", ":")).encode()
        _write_verified(backend, source_object_path(source_id, "", "metadata.json"), metadata, "application/json")
        backend.save_source(source)
        if backend.get_source(source_id) is None:
            raise MigrationError(f"Source row verification failed: {source_id}")
    for artifact in artifact_rows:
        backend.save_artifact(artifact)
    for item in plan.runtime_manifest["files"]:
        local_path = plan.staging_root / item["path"]
        _write_verified(backend, item["object_path"], local_path.read_bytes(), "application/octet-stream")
    version_manifest_path = f"runtime/versions/{plan.runtime_version}/manifest.json"
    manifest_data = json.dumps(plan.runtime_manifest, separators=(",", ":")).encode()
    _write_verified(backend, version_manifest_path, manifest_data, "application/json")
    for item in plan.runtime_manifest["files"]:
        if not backend.exists(item["object_path"]) or sha256(backend.read_bytes(item["object_path"])).hexdigest() != item["sha256"]:
            raise MigrationError("Versioned runtime verification failed before activation.")
    backend._request("POST", f"{backend.config.supabase_url}/rest/v1/runtime_manifests?on_conflict=manifest_key", json={"manifest_key": plan.runtime_version, "version": 1, "manifest_json": plan.runtime_manifest, "updated_at": plan.runtime_manifest["updated_at"]}, headers={"Prefer": "resolution=merge-duplicates,return=minimal", "Content-Type": "application/json"})
    backend._request("POST", f"{backend.config.supabase_url}/rest/v1/runtime_manifests?on_conflict=manifest_key", json={"manifest_key": "production", "version": 1, "manifest_json": plan.runtime_manifest, "updated_at": plan.runtime_manifest["updated_at"]}, headers={"Prefer": "resolution=merge-duplicates,return=minimal", "Content-Type": "application/json"})
    _write_verified(backend, RUNTIME_MANIFEST, manifest_data, "application/json")


def verify_remote(backend: SupabaseStorageBackend) -> dict[str, Any]:
    backend.initialize()
    sources = backend.list_sources()
    artifacts = backend.artifact_count()
    runs = len(backend._request("GET", f"{backend.config.supabase_url}/rest/v1/source_processing_runs?select=run_id").json())
    manifests = backend._request("GET", f"{backend.config.supabase_url}/rest/v1/runtime_manifests?select=manifest_key,manifest_json").json()
    active = json.loads(backend.read_bytes(RUNTIME_MANIFEST)) if backend.exists(RUNTIME_MANIFEST) else {}
    missing = []
    hash_failures = []
    for item in active.get("files", []):
        object_path = item.get("object_path") or f"runtime/files/{item['path']}"
        if not backend.exists(object_path): missing.append(object_path); continue
        if sha256(backend.read_bytes(object_path)).hexdigest() != item.get("sha256"): hash_failures.append(object_path)
    index_item = next((item for item in active.get("files", []) if item.get("path", "").endswith("zoning_chunks.sqlite3")), None)
    hydration_ok = False
    query_ok = False
    if index_item and not missing and not hash_failures:
        with tempfile.TemporaryDirectory(prefix="nuic-remote-verify-") as temporary:
            destination = Path(temporary)
            hydration_ok = backend.pull_runtime_bundle(destination)
            index = destination / index_item["path"]
            try:
                _validate_index(index, {"jersey_city_ldo", "jackson_hill_rdp", "journal_square_2060_rdp"})
                query_ok = True
            except MigrationError:
                query_ok = False
    active_sources = [row for row in sources if row.get("is_active") or str(row.get("status", "")).casefold() == "active"]
    return {"persisted_source_count": len(sources), "unique_active_source_count": len({_source_hash(row.get("metadata_json") or row) for row in active_sources}), "artifact_count": artifacts, "processing_run_count": runs, "manifest_count": len(manifests), "active_runtime_version": active.get("runtime_version") or active.get("version"), "manifest_referenced_object_count": len(active.get("files", [])), "missing_object_count": len(missing), "production_index_object_exists": bool(index_item and not any(str(item).endswith("zoning_chunks.sqlite3") for item in missing)), "production_index_sha256_matches": bool(index_item and not hash_failures), "production_index_hydration_test": hydration_ok, "query_smoke_test": query_ok}


def _print_report(report: dict[str, Any]) -> None:
    for key, value in report.items():
        print(f"{key}: {value}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="perform server-side writes")
    parser.add_argument("--verify-remote", action="store_true")
    parser.add_argument("--registry-path", type=Path)
    parser.add_argument("--source-manager-root", type=Path)
    parser.add_argument("--production-index-version")
    parser.add_argument("--recover-local-runtime", action="store_true")
    parser.add_argument("--source-id", action="append", default=[])
    args = parser.parse_args(argv)
    if args.verify_remote:
        try:
            config = _require_supabase_config()
            _print_report(verify_remote(SupabaseStorageBackend(config)))
            return 0
        except Exception as exc:
            print(f"Remote verification failed: {exc}")
            return 1
    plan = None
    try:
        plan = build_plan(registry_path=args.registry_path, source_manager_root=args.source_manager_root, production_index_version=args.production_index_version, selected_ids=set(args.source_id), recover_local_runtime=args.recover_local_runtime)
        print(f"Mode: {'apply' if args.apply else 'dry-run'}")
        print(f"Registry: {plan.registry_path}")
        print(f"Sources selected: {len(plan.sources)}")
        print(f"Duplicates excluded: {len(plan.duplicates)}")
        print(f"Objects selected: {plan.object_count}")
        print(f"Runtime version: {plan.runtime_version}")
        if not args.apply:
            print("No remote or local source data was changed. Use --apply to migrate.")
            return 0
        config = _require_supabase_config()
        publish_plan(plan, SupabaseStorageBackend(config))
        print("Migration and remote verification completed. Local source data was not modified.")
        return 0
    except Exception as exc:
        print(f"Migration failed: {exc}")
        print("The active manifest and local source data were not intentionally modified.")
        return 1
    finally:
        if plan is not None:
            shutil.rmtree(plan.staging_root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
