from __future__ import annotations

import os
from pathlib import Path, PurePosixPath


class RegistryPathError(ValueError):
    """A registry path is absolute, escaping, or outside its allowed root."""


def normalize_registry_relative_path(path: str | Path, project_root: str | Path) -> str:
    resolved_path = Path(path).resolve()
    resolved_root = Path(project_root).resolve()
    try:
        relative_path = resolved_path.relative_to(resolved_root)
    except ValueError as exc:
        raise RegistryPathError(
            "Registered fixture must be located inside the project root."
        ) from exc
    if not relative_path.parts or ".." in relative_path.parts:
        raise RegistryPathError("Registered fixture path is invalid.")
    return relative_path.as_posix()


def resolve_registered_path(relative_path: str, project_root: str | Path) -> Path:
    raw = str(relative_path).strip()
    # Registry representation is canonical POSIX, but tolerate legacy Windows
    # separators while validating and migrating existing entries.
    normalized = raw.replace("\\", "/")
    pure = PurePosixPath(normalized)
    if (
        not raw
        or Path(raw).is_absolute()
        or pure.is_absolute()
        or pure.anchor
        or ".." in pure.parts
    ):
        raise RegistryPathError("Registered path must be a safe project-relative path.")
    root = Path(project_root).resolve()
    candidate = root.joinpath(*pure.parts).resolve()
    if candidate != root and root not in candidate.parents:
        raise RegistryPathError("Registered path resolves outside the project root.")
    return candidate


def common_registration_root(fixture_root: str | Path, registry_path: str | Path) -> Path:
    fixture = Path(fixture_root).resolve()
    registry_parent = Path(registry_path).resolve().parent
    try:
        return Path(os.path.commonpath((fixture, registry_parent))).resolve()
    except ValueError as exc:
        raise RegistryPathError(
            "Fixture path escapes the allowed fixture root because the fixture "
            "and registry are located on different project volumes."
        ) from exc


def migrate_legacy_absolute_registry_path(
    stored_path: str,
    project_root: str | Path,
) -> str:
    candidate = Path(stored_path)
    if not candidate.is_absolute():
        resolved = resolve_registered_path(stored_path, project_root)
        return normalize_registry_relative_path(resolved, project_root)
    return normalize_registry_relative_path(candidate, project_root)
