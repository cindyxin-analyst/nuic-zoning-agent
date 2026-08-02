from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

import pymupdf

from src.registry_paths import (
    common_registration_root,
    migrate_legacy_absolute_registry_path,
    normalize_registry_relative_path,
)


FIXTURE_ROOT = Path("tests/fixtures/official_documents")
REGISTRY_PATH = Path("data/zoning_registry.json")


def register(
    document_id: str,
    file: str | Path,
    *,
    fixture_root: Path = FIXTURE_ROOT,
    registry_path: Path = REGISTRY_PATH,
) -> dict:
    root = fixture_root.resolve()
    path = Path(file).resolve()
    project_root = common_registration_root(root, registry_path)
    if path != root and root not in path.parents:
        raise ValueError("Fixture path escapes the allowed fixture root.")
    if not path.is_file() or path.suffix.casefold() != ".pdf":
        raise ValueError("Fixture must be an existing PDF.")
    data = path.read_bytes()
    if not data.startswith(b"%PDF"):
        raise ValueError("Fixture does not contain PDF magic bytes.")
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if pdf.needs_pass:
            raise ValueError("Encrypted fixtures are unsupported.")
        page_count = pdf.page_count
        if page_count <= 0:
            raise ValueError("Fixture PDF contains no pages.")
        identifying_text = " ".join(
            pdf[index].get_text("text") for index in range(min(page_count, 3))
        ).casefold()
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    registry_record = registry.get("documents", {}).get(document_id)
    if registry_record is None:
        raise ValueError(f"Document ID is not present in the production registry: {document_id}")
    registry_title = str(registry_record.get("document_title") or "").strip()
    title_tokens = [
        token for token in registry_title.casefold().replace("-", " ").split()
        if token not in {"redevelopment", "plan"}
    ]
    if (
        title_tokens
        and identifying_text.strip()
        and not all(token in identifying_text for token in title_tokens)
    ):
        raise ValueError("Fixture content does not match the registry document title.")
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next(
        (item for item in manifest["documents"] if item["document_id"] == document_id), None
    )
    if entry is None:
        raise ValueError("Document ID must already exist in the controlled manifest.")
    checksum = sha256(data).hexdigest()
    previous_checksum = entry.get("expected_checksum")
    if previous_checksum == checksum:
        canonical_path = normalize_registry_relative_path(path, project_root)
        stored_path = entry.get("relative_path")
        if stored_path:
            migrated_path = migrate_legacy_absolute_registry_path(
                str(stored_path), project_root
            )
            if migrated_path != canonical_path:
                raise ValueError(
                    "Registered fixture path conflicts with the current fixture identity."
                )
        if stored_path != canonical_path:
            entry["relative_path"] = canonical_path
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return entry
    if previous_checksum:
        history = entry.setdefault("registration_history", [])
        history.append({
            "checksum": previous_checksum,
            "registered_at": entry.get("registered_at"),
            "superseded_at": datetime.now(timezone.utc).isoformat(),
        })
        entry["fixture_status"] = "review_required"
    else:
        entry["fixture_status"] = "registered_pending_review"
    entry["local_filename"] = path.name
    entry["relative_path"] = normalize_registry_relative_path(path, project_root)
    entry["expected_checksum"] = checksum
    entry["byte_size"] = len(data)
    entry["registered_page_count"] = page_count
    entry["registered_at"] = datetime.now(timezone.utc).isoformat()
    # Registration is mechanical and never constitutes human review.
    entry["human_review_status"] = "pending"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return entry


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--document-id", required=True)
    parser.add_argument("--file", required=True)
    args = parser.parse_args()
    print(json.dumps(register(args.document_id, args.file), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
