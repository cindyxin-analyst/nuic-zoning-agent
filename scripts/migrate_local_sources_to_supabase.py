"""Migrate local Source Manager runtime data to Supabase (dry-run by default)."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.document_resolver import DEFAULT_REGISTRY_PATH, load_registry
from src.storage_backend import (
    StorageConfig,
    SupabaseStorageBackend,
    source_object_path,
)


def managed_sources(registry: dict, selected: set[str]) -> list[dict]:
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


def source_files(source: dict) -> list[tuple[str, Path]]:
    source_id = source["document_id"]
    output: list[tuple[str, Path]] = []
    local_value = source.get("local_path") or source.get("stored_file_path")
    if local_value and (ROOT / local_value).is_file():
        path = ROOT / local_value
        output.append((source_object_path(source_id, "original", path.name), path))
        if path.suffix.casefold() in {".html", ".htm", ".txt"}:
            name = "snapshot.html" if path.suffix.casefold() in {".html", ".htm"} else "content.txt"
            output.append((source_object_path(source_id, "website", name), path))
    processing = source.get("processing_result") or {}
    extracted = ROOT / str(processing.get("extracted_path") or "missing")
    if extracted.is_file():
        output.append((source_object_path(source_id, "extracted", "document.json"), extracted))
    chunks = ROOT / str(processing.get("chunks_path") or "missing")
    if chunks.is_dir():
        output.extend((source_object_path(source_id, "chunks", path.name), path) for path in chunks.glob("*.jsonl"))
    metadata = ROOT / "storage" / "source_manager" / "migration_metadata" / source_id / "metadata.json"
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="perform server-side writes")
    parser.add_argument("--source-id", action="append", default=[], help="limit migration; may be repeated")
    args = parser.parse_args()
    registry = load_registry(DEFAULT_REGISTRY_PATH)
    sources = managed_sources(registry, set(args.source_id))
    files = [(source, source_files(source)) for source in sources]
    print(f"Mode: {'apply' if args.apply else 'dry-run'}")
    print(f"Sources selected: {len(sources)}")
    print(f"Objects selected: {sum(len(items) + 1 for _, items in files)}")
    if not args.apply:
        print("No remote or local data was changed. Use --apply to migrate.")
        return 0

    config = StorageConfig.from_sources()
    if config.mode != "supabase":
        print("Migration failed: set NUIC_STORAGE_MODE=supabase and configure server-side credentials.")
        return 2
    backend = SupabaseStorageBackend(config)
    migrated = skipped = failed = 0
    try:
        backend.initialize()
        for source, artifacts in files:
            try:
                source_id = source["document_id"]
                for object_path, local_path in artifacts:
                    data = local_path.read_bytes()
                    if backend.exists(object_path) and sha256(backend.read_bytes(object_path)).digest() == sha256(data).digest():
                        skipped += 1
                    else:
                        backend.write_bytes(object_path, data, overwrite=True)
                        if sha256(backend.read_bytes(object_path)).digest() != sha256(data).digest():
                            raise RuntimeError("remote hash verification failed")
                        migrated += 1
                metadata = json.dumps(source, ensure_ascii=False, separators=(",", ":")).encode()
                metadata_path = source_object_path(source_id, "", "metadata.json")
                backend.write_bytes(metadata_path, metadata, "application/json", overwrite=True)
                backend.save_source(source)
                if backend.get_source(source_id) is None:
                    raise RuntimeError("source row verification failed")
                migrated += 1
            except Exception:
                failed += 1
        if failed == 0:
            backend.push_runtime_bundle(ROOT)
    except Exception:
        failed += 1
    print(f"Migrated: {migrated}")
    print(f"Skipped: {skipped}")
    print(f"Failed: {failed}")
    if failed:
        print("Migration did not delete or modify any local source data.")
        return 1
    print("Migration and remote verification completed. Local source data was not modified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
