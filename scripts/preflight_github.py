"""Read-only checks for safely publishing this repository to GitHub."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
WARN_SIZE = 25 * 1024 * 1024
ERROR_SIZE = 90 * 1024 * 1024
REQUIRED_FILES = ("streamlit_app.py", "requirements.txt", ".env.example", ".gitignore")
ALLOWED_ENV_FILES = {".env.example", ".env.sample"}
SENSITIVE_NAMES = {"secrets.toml", "credentials.json"}
SENSITIVE_SUFFIXES = {".pem", ".key"}
SCAN_SUFFIXES = {".py", ".toml", ".ini", ".cfg", ".yaml", ".yml", ".json", ".md", ".txt", ".ps1", ".sh"}
SCAN_ROOTS = ("src", "scripts", "tests", "config", "skills")
ABSOLUTE_PATH = re.compile(r"(?i)(?:[A-Z]:[\\/](?:Users|Job|Documents|Desktop)[\\/]|/(?:Users|home)/[^/\s]+/)")


def git_files(*args: str) -> list[str]:
    result = subprocess.run(
        ["git", *args], cwd=ROOT, check=False, capture_output=True, text=True
    )
    if result.returncode:
        print("ERROR: unable to inspect Git index.")
        return []
    return [line for line in result.stdout.splitlines() if line]


def tracked_sensitive(path: str) -> bool:
    item = PurePosixPath(path)
    name = item.name.casefold()
    if name.startswith(".env") and name not in ALLOWED_ENV_FILES:
        return True
    return name in SENSITIVE_NAMES or item.suffix.casefold() in SENSITIVE_SUFFIXES


def check_gitignore() -> list[str]:
    required = (".env", ".streamlit/secrets.toml", "**/secrets.toml", "*.pem", "*.key", "credentials.json")
    text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    return [pattern for pattern in required if pattern not in text.splitlines()]


def check_absolute_paths() -> list[str]:
    findings: list[str] = []
    for root_name in SCAN_ROOTS:
        base = ROOT / root_name
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix.casefold() not in SCAN_SUFFIXES:
                continue
            try:
                lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            for number, line in enumerate(lines, 1):
                if ABSOLUTE_PATH.search(line):
                    findings.append(f"{path.relative_to(ROOT).as_posix()}:{number}")
    return findings


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []
    tracked = git_files("ls-files")

    for name in REQUIRED_FILES:
        if not (ROOT / name).is_file():
            errors.append(f"missing required file: {name}")

    for path in tracked:
        if tracked_sensitive(path):
            errors.append(f"sensitive file is tracked: {path}")
        file_path = ROOT / path
        try:
            size = file_path.stat().st_size
        except OSError:
            continue
        if size >= ERROR_SIZE:
            errors.append(f"tracked file is at least 90 MB: {path} ({size / 1024 / 1024:.2f} MB)")
        elif size >= WARN_SIZE:
            warnings.append(f"tracked file is at least 25 MB: {path} ({size / 1024 / 1024:.2f} MB)")

    missing_ignores = check_gitignore() if (ROOT / ".gitignore").is_file() else []
    for pattern in missing_ignores:
        errors.append(f".gitignore is missing secret pattern: {pattern}")

    for location in check_absolute_paths():
        errors.append(f"hard-coded local absolute path: {location}")

    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        print(f"Preflight failed with {len(errors)} error(s) and {len(warnings)} warning(s).")
        return 1
    print(f"Preflight passed with {len(warnings)} warning(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
