from hashlib import sha256
import json
from pathlib import Path

import pymupdf
import pytest

from scripts.register_official_fixture import register
from src.registry_paths import (
    RegistryPathError,
    migrate_legacy_absolute_registry_path,
    normalize_registry_relative_path,
    resolve_registered_path,
)


def _pdf(path: Path, text: str) -> None:
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((72, 72), text)
        document.save(path)


def test_registration_is_idempotent_and_uses_relative_path(tmp_path: Path):
    root = tmp_path / "fixtures"
    root.mkdir()
    fixture = root / "plan.pdf"
    _pdf(fixture, "Jackson Hill Redevelopment Plan")
    (root / "manifest.json").write_text(json.dumps({
        "schema_version": "official-fixture-manifest-v1",
        "documents": [{"document_id": "jackson_hill_rdp", "human_review_status": "pending"}],
    }), encoding="utf-8")
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({"documents": {
        "jackson_hill_rdp": {"document_title": "Jackson Hill Redevelopment Plan"}
    }}), encoding="utf-8")
    first = register("jackson_hill_rdp", fixture, fixture_root=root, registry_path=registry)
    second = register("jackson_hill_rdp", fixture, fixture_root=root, registry_path=registry)
    assert first == second
    assert second["expected_checksum"] == sha256(fixture.read_bytes()).hexdigest()
    assert second["relative_path"].endswith("fixtures/plan.pdf")
    assert not Path(second["relative_path"]).is_absolute()
    assert second["human_review_status"] == "pending"


def test_unknown_registry_id_and_cross_document_content_are_rejected(tmp_path: Path):
    root = tmp_path / "fixtures"
    root.mkdir()
    fixture = root / "plan.pdf"
    _pdf(fixture, "Jackson Avenue Redevelopment Plan")
    (root / "manifest.json").write_text(json.dumps({
        "documents": [{"document_id": "jackson_hill_rdp"}]
    }), encoding="utf-8")
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({"documents": {
        "jackson_hill_rdp": {"document_title": "Jackson Hill Redevelopment Plan"}
    }}), encoding="utf-8")
    with pytest.raises(ValueError, match="does not match"):
        register("jackson_hill_rdp", fixture, fixture_root=root, registry_path=registry)
    with pytest.raises(ValueError, match="not present"):
        register("missing", fixture, fixture_root=root, registry_path=registry)


def _registration_setup(tmp_path: Path):
    root = tmp_path / "fixtures"
    root.mkdir()
    fixture = root / "plan.pdf"
    _pdf(fixture, "Jackson Hill Redevelopment Plan")
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps({
        "schema_version": "official-fixture-manifest-v1",
        "documents": [{"document_id": "jackson_hill_rdp", "human_review_status": "pending"}],
    }), encoding="utf-8")
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({"documents": {
        "jackson_hill_rdp": {"document_title": "Jackson Hill Redevelopment Plan"}
    }}), encoding="utf-8")
    return root, fixture, manifest, registry


def test_first_registration_succeeds(tmp_path):
    root, fixture, _, registry = _registration_setup(tmp_path)
    assert register("jackson_hill_rdp", fixture, fixture_root=root, registry_path=registry)


def test_second_registration_succeeds_without_rewrite_or_duplicate(tmp_path):
    root, fixture, manifest, registry = _registration_setup(tmp_path)
    first = register("jackson_hill_rdp", fixture, fixture_root=root, registry_path=registry)
    first_bytes = manifest.read_bytes()
    second = register("jackson_hill_rdp", fixture, fixture_root=root, registry_path=registry)
    saved = json.loads(manifest.read_text(encoding="utf-8"))
    assert second == first
    assert manifest.read_bytes() == first_bytes
    assert len(saved["documents"]) == 1
    assert second["expected_checksum"] == first["expected_checksum"]


def test_registry_path_is_relative_posix_and_resolves(tmp_path):
    root, fixture, _, registry = _registration_setup(tmp_path)
    entry = register("jackson_hill_rdp", fixture, fixture_root=root, registry_path=registry)
    stored = entry["relative_path"]
    assert stored == "fixtures/plan.pdf"
    assert "\\" not in stored and Path(stored).drive == ""
    assert resolve_registered_path(stored, tmp_path) == fixture.resolve()


def test_runtime_path_is_not_serialized_publicly(tmp_path):
    stored = normalize_registry_relative_path(tmp_path / "fixtures/plan.pdf", tmp_path)
    assert str(tmp_path.resolve()) not in stored


def test_knowledge_artifact_serializes_registry_path_not_runtime_path():
    source = Path("src/knowledge_runtime.py").read_text(encoding="utf-8")
    assert '"local_path": str(source.local_path)' in source
    artifact = json.loads(Path(
        "storage/extracted/jersey_city_residential_property_guide.json"
    ).read_text(encoding="utf-8"))
    assert artifact["local_path"].startswith("storage/")
    assert not Path(artifact["local_path"]).is_absolute()


@pytest.mark.parametrize("stored", ["../outside.pdf", "fixtures/../../outside.pdf"])
def test_parent_traversal_rejected(tmp_path, stored):
    with pytest.raises(RegistryPathError):
        resolve_registered_path(stored, tmp_path)


def test_external_path_rejected(tmp_path):
    external = tmp_path.parent / "outside.pdf"
    with pytest.raises(RegistryPathError):
        normalize_registry_relative_path(external, tmp_path)


def test_windows_and_posix_separator_resolve_identically(tmp_path):
    assert resolve_registered_path("fixtures\\plan.pdf", tmp_path) == resolve_registered_path(
        "fixtures/plan.pdf", tmp_path
    )


def test_legacy_absolute_path_inside_project_migrates(tmp_path):
    fixture = tmp_path / "fixtures" / "plan.pdf"
    assert migrate_legacy_absolute_registry_path(str(fixture), tmp_path) == "fixtures/plan.pdf"


def test_legacy_absolute_path_outside_project_rejected(tmp_path):
    with pytest.raises(RegistryPathError):
        migrate_legacy_absolute_registry_path(str(tmp_path.parent / "outside.pdf"), tmp_path)
