from pathlib import Path

import pytest

from scripts.register_official_fixture import register
from src.registry_paths import RegistryPathError, common_registration_root


def test_registration_rejects_path_outside_fixture_root(tmp_path: Path):
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"%PDF-1.4")
    with pytest.raises(ValueError, match="escapes"):
        register("x", outside, fixture_root=tmp_path / "allowed")


@pytest.mark.parametrize("relative", ("../outside.pdf", "../allowed-sibling/plan.pdf"))
def test_registration_rejects_parent_and_sibling_prefix_escapes(tmp_path: Path, relative: str):
    root = tmp_path / "allowed"
    root.mkdir()
    candidate = root / relative
    candidate.parent.mkdir(parents=True, exist_ok=True)
    candidate.write_bytes(b"%PDF-1.4")
    with pytest.raises(ValueError, match="escapes"):
        register("x", candidate, fixture_root=root, registry_path=tmp_path / "registry.json")


def test_registration_rejects_symlink_escape_when_supported(tmp_path: Path):
    root = tmp_path / "allowed"
    root.mkdir()
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"%PDF-1.4")
    link = root / "linked.pdf"
    try:
        link.symlink_to(outside)
    except (NotImplementedError, OSError):
        pytest.skip("File symlinks are not available on this platform.")
    with pytest.raises(ValueError, match="escapes"):
        register("x", link, fixture_root=root, registry_path=tmp_path / "registry.json")


def test_cross_volume_error_uses_escape_semantics(tmp_path: Path, monkeypatch):
    def different_volumes(*_args, **_kwargs):
        raise ValueError("Paths don't have the same drive")

    monkeypatch.setattr("src.registry_paths.os.path.commonpath", different_volumes)
    with pytest.raises(RegistryPathError, match="escapes"):
        common_registration_root(tmp_path / "fixtures", tmp_path / "registry.json")
